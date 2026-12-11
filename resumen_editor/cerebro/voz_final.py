"""Voz final: ubica cada frase del guion aprobado dentro de UNA grabación larga (por ejemplo, la de Fish Audio).

Fish Audio entrega un solo archivo con todo el guion leído de corrido. Para montar el video hace falta saber
dónde empieza y dónde termina cada frase. Aquí:

1. Se buscan los silencios del audio (energía por tramos de 20 ms).
2. Se transcribe la voz por trozos (entre silencios, de 20 s como mucho) con el mismo Whisper de la app.
3. Las palabras oídas se emparejan con las del guion, en orden (difflib). Solo los nombres propios aceptan
   una escritura parecida («Harding» por «Hardin»): si cambia otra palabra («salta» por «salva») la frase
   queda para revisar, porque puede cambiar lo que pasa.
4. Cada frase recibe el tiempo de su primera y su última palabra emparejadas, y sus bordes se llevan a la
   pausa más cercana (también pausas cortas, desde 50 ms). El corte entre dos frases cae en medio de esa
   pausa, así la pausa que dejó la voz se respeta y no se cortan sílabas.
5. Se avisa lo que hay que revisar: frases que faltan o se oyen a medias, palabras decisivas perdidas o
   añadidas («no», «nunca», cifras), palabras cambiadas, frases repetidas (aunque sean de dos palabras) y
   voz que no está en el guion.

El tiempo de cada palabra DENTRO de una frase es una estimación (se reparte el tramo según el largo de las
palabras): sirve para cortar por frase, no para fijar el instante de una acción imprescindible. Para esas
frases se entrega `ancla_sugerida` y la frase queda para revisar, hasta que alguien confirme el instante
escuchando la grabación.

El resultado sigue el contrato de docs/20-contrato-voz-final.md (lo usa el montaje).
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

VERSION = 2
SR = 16000
MARCO_S = 0.02            # tramo de energía
SILENCIO_MIN_S = 0.12     # pausa que separa trozos para Whisper
PAUSA_CORTA_S = 0.05      # pausa mínima que sirve como borde entre dos frases
TROZO_MAX_S = 20.0        # Whisper trabaja mejor con trozos cortos
TROZO_MIN_S = 1.0         # trozos más cortos se juntan con el siguiente
AJUSTE_S = 0.8            # distancia máxima para llevar un borde a la pausa más cercana
PARECIDO_MIN = 0.72       # parecido mínimo para aceptar un nombre propio mal escrito
COBERTURA_OK = 0.8        # parte del guion de la frase que debe oírse para darla por buena
COBERTURA_MIN = 0.35      # por debajo de esto la frase se da por faltante
SOBRANTE_MIN_PALABRAS = 3
BORDE_S = 0.04            # aire que se deja antes y después de la voz si no hay pausa

# palabras que, si se pierden o aparecen de más, cambian el sentido de la frase
DECISIVAS = {"no", "nunca", "jamas", "ni", "tampoco", "nadie", "nada", "ningun", "ninguna", "ninguno", "sin",
             "cero", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez",
             "once", "doce", "veinte", "treinta", "cien", "ciento", "mil", "millon", "millones", "primero",
             "primera", "segundo", "segunda", "ultimo", "ultima", "antes", "despues", "vivo", "viva", "muerto",
             "muerta"}


# ---------------------------------------------------------------- audio
def leer(wav: Path) -> np.ndarray:
    datos = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(wav), "-ac", "1", "-ar", str(SR),
                            "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(datos, np.float32).copy()


def silencios(a: np.ndarray, minimo: float = SILENCIO_MIN_S) -> list[list[float]]:
    """Tramos callados: más de 30 dB por debajo del habla fuerte y de al menos `minimo` segundos."""
    m = int(MARCO_S * SR)
    n = len(a) // m
    if n == 0:
        return []
    rms = np.sqrt(np.mean(a[:n * m].reshape(n, m) ** 2, axis=1)) + 1e-9
    db = 20 * np.log10(rms)
    callado = db < max(np.percentile(db, 95) - 30, -60)
    salida, ini = [], None
    for i, c in enumerate(np.append(callado, False)):
        if c and ini is None:
            ini = i
        elif not c and ini is not None:
            if (i - ini) * MARCO_S >= minimo - 1e-9:
                salida.append([round(ini * MARCO_S, 3), round(i * MARCO_S, 3)])
            ini = None
    return salida


def _trozos(dur: float, calla: list[list[float]]) -> list[list[float]]:
    """Tramos con voz entre pausas. Se transcribe cada tramo por separado para que el tiempo de cada palabra
    quede encerrado en su tramo (las frases casi siempre terminan en una pausa); los tramos de menos de
    1 s se juntan con el siguiente, porque Whisper entiende mal una palabra suelta."""
    habla, t = [], 0.0
    for s, e in calla:
        if s - t > 0.05:
            habla.append([t, s])
        t = e
    if dur - t > 0.05:
        habla.append([t, dur])
    trozos: list[list[float]] = []
    for s, e in habla:
        if trozos and (trozos[-1][1] - trozos[-1][0] < TROZO_MIN_S or e - s < 0.35) and e - trozos[-1][0] <= TROZO_MAX_S:
            trozos[-1][1] = e
        else:
            trozos.append([s, e])
    salida = []
    for s, e in trozos:
        while e - s > TROZO_MAX_S:  # sin pausas: se parte a la fuerza
            salida.append([s, s + TROZO_MAX_S])
            s += TROZO_MAX_S
        salida.append([s, e])
    return salida


# ---------------------------------------------------------------- texto
def _sin_tildes(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).replace("ñ", "ñ").replace("Ñ", "Ñ")
    return "".join(c for c in t if not unicodedata.combining(c))


def _fichas(texto: str) -> list[tuple[str, bool]]:
    """Palabras normalizadas y si son nombre propio (mayúscula que no abre oración)."""
    t = _sin_tildes(re.sub(r"\[[^\]]*\]", " ", texto or ""))
    salida, abre = [], True
    for m in re.finditer(r"[A-Za-zÑñ0-9]+|[.!?¿¡…:;\n]", t):
        w = m.group(0)
        if not w[0].isalnum():
            abre = True
            continue
        salida.append((w.lower(), w[0].isupper() and not abre))
        abre = False
    return salida


def normal(texto: str) -> list[str]:
    return [w for w, _ in _fichas(texto)]


def _parecidas(a: str, b: str) -> bool:
    return len(a) > 2 and len(b) > 2 and SequenceMatcher(None, a, b).ratio() >= PARECIDO_MIN


def _palabras_oidas(trozos: list[list[float]], textos: list[str], calla: list[list[float]]) -> list[dict]:
    """Cada palabra oída con su tiempo ESTIMADO: el tiempo con voz del trozo se reparte según el largo de
    cada palabra, saltando las pausas internas."""
    oidas = []
    for (s, e), txt in zip(trozos, textos):
        pals = normal(txt)
        if not pals:
            continue
        tramos, t = [], s
        for a, b in ([max(s, a), min(e, b)] for a, b in calla if b > s and a < e):
            if a > t:
                tramos.append([t, a])
            t = max(t, b)
        if e > t:
            tramos.append([t, e])
        tramos = tramos or [[s, e]]
        total = sum(b - a for a, b in tramos)
        pesos = np.array([len(p) + 1 for p in pals], float)
        bordes = np.concatenate([[0], np.cumsum(pesos)]) / pesos.sum() * total

        def a_tiempo(x):  # segundos de voz acumulada → segundo del audio
            for a, b in tramos:
                if x <= b - a + 1e-9:
                    return a + x
                x -= b - a
            return tramos[-1][1]
        for k, p in enumerate(pals):
            oidas.append({"p": p, "ini": float(a_tiempo(bordes[k] + 1e-6)), "fin": float(a_tiempo(bordes[k + 1] - 1e-6))})
    return oidas


def _emparejar(guion: list[str], oidas: list[str]) -> dict[int, int]:
    """Índice de palabra del guion → índice de palabra oída, en orden. Bloques exactos con difflib; en los
    huecos entre bloques, palabras parecidas una a una (luego se decide si el parecido es aceptable)."""
    pares: dict[int, int] = {}
    ga = oa = 0
    for bloque in SequenceMatcher(None, guion, oidas, autojunk=False).get_matching_blocks():
        j = oa
        for i in range(ga, bloque.a):
            for k in range(j, min(bloque.b, j + 3)):
                if guion[i] == oidas[k] or _parecidas(guion[i], oidas[k]):
                    pares[i], j = k, k + 1
                    break
        for d in range(bloque.size):
            pares[bloque.a + d] = bloque.b + d
        ga, oa = bloque.a + bloque.size, bloque.b + bloque.size
    return pares


# ---------------------------------------------------------------- alinear
def huella(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _pausa_cercana(t: float, calla: list[list[float]], lado: int) -> list[float] | None:
    """La pausa cuyo borde (su comienzo si lado=0, su final si lado=1) queda más cerca de t, a menos de
    AJUSTE_S segundos."""
    c = min(calla, key=lambda c: abs(c[lado] - t), default=None)
    return c if c is not None and abs(c[lado] - t) <= AJUSTE_S else None


def reconocedor(carpeta_whisper: Path, idioma: str = "es"):
    """El Whisper de la app (modelos.ruta("whisper"))."""
    import sherpa_onnx
    w = Path(carpeta_whisper)
    return sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=str(next(w.glob("*encoder*.onnx"))), decoder=str(next(w.glob("*decoder*.onnx"))),
        tokens=str(next(w.glob("*tokens*.txt"))), language=idioma, task="transcribe", num_threads=4)


def transcribir(wav: Path, rec, aviso=None) -> tuple[list[list[float]], list[str]]:
    from . import whisper_util as A
    a = leer(wav)
    trozos = _trozos(len(a) / SR, silencios(a))
    textos = []
    for k, (s, e) in enumerate(trozos):
        textos.append(A.decodificar(rec, a, SR, s, e))
        if aviso:
            aviso("Escuchando la voz final", 100 * (k + 1) / max(1, len(trozos)))
    return trozos, textos


def _revisar(item: dict, aviso: str) -> None:
    if aviso not in item["avisos"]:
        item["avisos"].append(aviso)
    if item["estado"] == "ok":
        item["estado"] = "revisar"


def alinear(wav: Path, frases: list[dict], rec=None, transcripcion=None, aviso=None) -> dict:
    """`frases`: [{"id": 1, "hablado": "texto sin marcas"}, …] en el orden del guion (vale también "texto":
    se le quitan las marcas). Opcional por frase: `ancla` ({"voz": segundo dentro de la voz provisional, …})
    y `dur_provisional` (largo de esa voz), para calcular `ancla_sugerida`.
    `rec`: reconocedor de Whisper. `transcripcion`: (trozos, textos) ya hechos (pruebas)."""
    wav = Path(wav)
    a = leer(wav)
    dur = len(a) / SR
    calla = silencios(a)
    cortas = silencios(a, PAUSA_CORTA_S)
    trozos, textos = transcripcion if transcripcion is not None else transcribir(wav, rec, aviso)
    oidas = _palabras_oidas(trozos, textos, calla)

    guion, nombre, duena = [], [], []
    for k, f in enumerate(frases):
        for w, es_nombre in _fichas(f.get("hablado") or f.get("texto", "")):
            guion.append(w)
            nombre.append(es_nombre)
            duena.append(k)
    pares = _emparejar(guion, [o["p"] for o in oidas])

    salida = []
    for k, f in enumerate(frases):
        mias = [i for i, d in enumerate(duena) if d == k]
        emparejadas = sorted(pares[i] for i in mias if i in pares)
        item = {"id": f["id"], "inicio": None, "fin": None, "corte_antes": None, "corte_despues": None,
                "pausa_despues": None, "cobertura": 0.0, "estado": "ok", "avisos": [], "oido": "",
                "palabras": [], "ancla_sugerida": None}
        salida.append(item)
        # cobertura: solo cuentan las palabras iguales y los nombres propios mal escritos
        cambiadas = [(guion[i], oidas[pares[i]]["p"]) for i in mias
                     if i in pares and guion[i] != oidas[pares[i]]["p"] and not nombre[i]]
        buenas = [i for i in mias if i in pares and (guion[i] == oidas[pares[i]]["p"] or nombre[i])]
        cobertura = round(len(buenas) / len(mias), 2) if mias else 0.0
        item["cobertura"] = cobertura
        if not emparejadas or len(emparejadas) / max(1, len(mias)) < COBERTURA_MIN:
            item["estado"] = "falta"
            item["avisos"].append("No se oye en la grabación." if not emparejadas else
                                  f"Solo se oye el {int(cobertura * 100)} % de la frase.")
            continue
        # palabras sueltas lejos del resto (un «pero» de otra frase) no deben estirar la frase
        bloques = [[emparejadas[0]]]
        for x in emparejadas[1:]:
            if x - bloques[-1][-1] > 6:
                bloques.append([x])
            else:
                bloques[-1].append(x)
        principal = max(bloques, key=len)
        i0, i1 = principal[0], principal[-1]
        item["inicio"], item["fin"] = round(oidas[i0]["ini"], 3), round(oidas[i1]["fin"], 3)
        item["oido"] = " ".join(o["p"] for o in oidas[i0:i1 + 1])
        item["_i"] = (i0, i1)
        if cobertura < COBERTURA_OK:
            faltan = [guion[i] for i in mias if i not in pares]
            _revisar(item, f"Se oye distinta o incompleta ({int(cobertura * 100)} %)"
                     + (": no se oye «" + " ".join(faltan[:8]) + ("…" if len(faltan) > 8 else "") + "»." if faltan else "."))
        for g, o in cambiadas[:3]:
            _revisar(item, f"Se oye «{o}» donde el guion dice «{g}».")
        for i in mias:
            if guion[i] in DECISIVAS and i not in pares:
                _revisar(item, f"No se oye «{guion[i]}»: puede cambiar el sentido de la frase.")
        usadas_frase = {pares[i] for i in mias if i in pares}
        for j in range(i0, i1 + 1):
            if j not in usadas_frase and oidas[j]["p"] in DECISIVAS:
                _revisar(item, f"Se oye «{oidas[j]['p']}», que no está en el guion: puede cambiar el sentido.")

    # bordes: el inicio va al final de la pausa más cercana y el fin al comienzo de la siguiente pausa; el
    # corte se hace en medio de esas pausas, así la pausa que dejó la voz se respeta y lo que haya entre dos
    # frases (una repetición, un ruido) queda fuera de ambas. Sirven también las pausas cortas (≥ 50 ms).
    con_tiempo = [x for x in salida if x["inicio"] is not None]
    for x in con_tiempo:
        c = _pausa_cercana(x["inicio"], cortas, 1)
        if c and c[1] < x["fin"]:
            x["inicio"], x["_antes"] = round(c[1], 3), c
        c = _pausa_cercana(x["fin"], cortas, 0)
        if c and c[0] > x["inicio"]:
            x["fin"], x["_despues"] = round(c[0], 3), c
    for n, x in enumerate(con_tiempo):
        sig = con_tiempo[n + 1] if n + 1 < len(con_tiempo) else None
        if sig is not None and sig["inicio"] <= x["fin"]:
            # los bordes estimados se cruzan: buscar una pausa corta real cerca del punto de cambio
            medio = (x["fin"] + sig["inicio"]) / 2
            c = min((c for c in cortas if x["inicio"] < c[0] and c[1] < sig["fin"]
                     and abs((c[0] + c[1]) / 2 - medio) <= 0.5),
                    key=lambda c: abs((c[0] + c[1]) / 2 - medio), default=None)
            if c:
                x["fin"], sig["inicio"], x["_despues"], sig["_antes"] = round(c[0], 3), round(c[1], 3), c, c
            else:  # la voz no dejó ninguna pausa entre ellas
                x["fin"], sig["inicio"] = round(medio, 3), round(medio, 3)
                x.pop("_despues", None)
                sig.pop("_antes", None)
                _revisar(x, "Sin pausa con la frase siguiente: revisa que el corte no se coma una sílaba.")
        x["pausa_despues"] = round(sig["inicio"] - x["fin"], 3) if sig else None
    for x in con_tiempo:
        antes, despues = x.pop("_antes", None), x.pop("_despues", None)
        x["corte_antes"] = round((antes[0] + antes[1]) / 2 if antes else max(0.0, x["inicio"] - BORDE_S), 3)
        x["corte_despues"] = round((despues[0] + despues[1]) / 2 if despues else min(dur, x["fin"] + BORDE_S), 3)
    for n in range(len(con_tiempo) - 1):
        x, sig = con_tiempo[n], con_tiempo[n + 1]
        if x["corte_despues"] > sig["corte_antes"]:  # nunca más allá del corte de la vecina
            medio = round((x["fin"] + sig["inicio"]) / 2, 3)
            x["corte_despues"], sig["corte_antes"] = medio, medio
        if x["pausa_despues"] is not None and x["pausa_despues"] > 1.5:
            x["avisos"].append(f"Pausa larga de {x['pausa_despues']:.1f} s después de esta frase.")

    # palabras de cada frase (tiempo estimado) y ancla sugerida
    for x, f in zip(salida, frases):
        i = x.pop("_i", None)
        if i is None:
            continue
        x["palabras"] = [{"p": o["p"], "inicio": round(max(x["inicio"], o["ini"]), 3),
                          "fin": round(min(x["fin"], o["fin"]), 3)} for o in oidas[i[0]:i[1] + 1]]
        ancla = f.get("ancla")
        if ancla:
            dur_prov = f.get("dur_provisional")
            rel = (ancla.get("voz", 0) / dur_prov) if dur_prov else 0.5
            x["ancla_sugerida"] = round(x["inicio"] + min(max(rel, 0.0), 1.0) * (x["fin"] - x["inicio"]), 3)
            _revisar(x, "Tiene un momento imprescindible: confirma su instante escuchando la voz final "
                        "(el sugerido es aproximado).")

    # voz oída que no es de ninguna frase: repeticiones (aunque sean de una o dos palabras) o texto de más
    usadas = set(pares.values())
    frases_norm = [normal(f.get("hablado") or f.get("texto", "")) for f in frases]
    sobrantes, racha = [], []
    for j in range(len(oidas) + 1):
        if j < len(oidas) and j not in usadas:
            racha.append(j)
            continue
        if racha:
            palabras = [oidas[r]["p"] for r in racha]
            repite = None
            for x, f, fn in zip(salida, frases, frases_norm):
                corta = len(fn) <= 3
                if fn and ((corta and palabras == fn)
                           or (not corta and SequenceMatcher(None, fn, palabras).ratio() >= 0.6)):
                    repite = (x, f)
                    break
            if repite or len(racha) >= SOBRANTE_MIN_PALABRAS:
                item = {"inicio": round(oidas[racha[0]]["ini"], 3), "fin": round(oidas[racha[-1]]["fin"], 3),
                        "texto": " ".join(palabras), "aviso": "Se oye algo que no está en el guion."}
                if repite:
                    x, f = repite
                    item["aviso"], item["repite"] = f"Repite la frase {f['id']}.", f["id"]
                    cual = "la primera" if x["inicio"] is not None and x["inicio"] < item["inicio"] else "la última"
                    _revisar(x, f"La voz la dijo dos veces: se usa {cual} lectura.")
                sobrantes.append(item)
        racha = []

    for x in salida:  # la «pausa larga» que en realidad es una repetición ya tiene su aviso
        if any(x["fin"] is not None and x["fin"] <= sb["inicio"] and x["pausa_despues"] is not None
               and sb["fin"] <= x["fin"] + x["pausa_despues"] + 0.3 for sb in sobrantes):
            x["avisos"] = [a for a in x["avisos"] if not a.startswith("Pausa larga")]

    cuenta = {e: sum(x["estado"] == e for x in salida) for e in ("ok", "revisar", "falta")}
    return {"version": VERSION, "wav": wav.name, "sha256": huella(wav), "duracion": round(dur, 3),
            "tiempos_palabra": "estimados", "frases": salida, "sobrantes": sobrantes, "resumen": cuenta}


def cortar(wav: Path, resultado: dict, carpeta: Path) -> list[Path]:
    """Un WAV por frase ({id:03d}.wav) entre corte_antes y corte_despues, con fundidos de 10 ms para que no
    suene un clic. Va en su propia carpeta (voz_final/voz), nunca en la de la voz provisional. Cada archivo
    se escribe aparte y se mueve al final, así un corte a medias no pisa uno bueno. Las frases que faltan no
    se escriben."""
    from ..archivos import temporal
    if resultado.get("sha256") != huella(Path(wav)):
        raise ValueError("La grabación cambió desde que se alineó: vuelve a alinearla.")
    carpeta.mkdir(parents=True, exist_ok=True)
    hechos = []
    for x in resultado["frases"]:
        if x["corte_antes"] is None:
            continue
        destino = carpeta / f"{x['id']:03d}.wav"
        dur = x["corte_despues"] - x["corte_antes"]
        with temporal(destino) as tmp:
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{x['corte_antes']:.3f}", "-t", f"{dur:.3f}",
                            "-i", str(wav), "-af", f"afade=t=in:d=0.01,afade=t=out:st={max(0.0, dur - 0.01):.3f}:d=0.01",
                            "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(tmp)], check=True)
        hechos.append(destino)
    return hechos


def guardar(resultado: dict, destino: Path) -> None:
    from ..archivos import guardar_json
    guardar_json(destino, resultado)
