"""Voz final: ubica cada frase del guion aprobado dentro de UNA grabación larga (por ejemplo, la de Fish Audio).

Fish Audio entrega un solo WAV con todo el guion leído de corrido. Para montar el video hace falta saber
dónde empieza y dónde termina cada frase. Aquí:

1. Se buscan los silencios del WAV (energía por tramos de 20 ms).
2. Se transcribe la voz por trozos (entre silencios, de 20 s como mucho) con el mismo Whisper de la app.
3. Las palabras oídas se emparejan con las palabras del guion, en orden (difflib), aceptando palabras
   parecidas («Harding» por «Hardin»).
4. Cada frase recibe el tiempo de su primera y su última palabra emparejadas, y sus bordes se llevan al
   silencio más cercano para no cortar sílabas. El corte entre dos frases cae en medio de la pausa que las
   separa, así la pausa que dejó la voz se respeta.
5. Se avisa lo que hay que revisar: frases que faltan, frases leídas a medias o con palabras distintas,
   frases repetidas y trozos que se oyen pero no están en el guion.

El resultado sigue el contrato de docs/20-contrato-voz-final.md (lo usa el montaje).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

VERSION = 1
SR = 16000
MARCO_S = 0.02            # tramo de energía
SILENCIO_MIN_S = 0.12     # pausas más cortas no separan frases
TROZO_MAX_S = 20.0        # Whisper trabaja mejor con trozos cortos
TROZO_MIN_S = 1.0         # trozos más cortos se juntan con el siguiente
AJUSTE_S = 0.8            # distancia máxima para llevar un borde a la pausa más cercana
PARECIDO_MIN = 0.72       # dos palabras se consideran la misma desde este parecido
COBERTURA_OK = 0.8        # parte del guion de la frase que debe oírse para darla por buena
COBERTURA_MIN = 0.35      # por debajo de esto la frase se da por faltante
SOBRANTE_MIN_PALABRAS = 3
BORDE_S = 0.04            # aire que se deja antes y después de la voz si no hay pausa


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
            if (i - ini) * MARCO_S >= minimo:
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
def normal(texto: str) -> list[str]:
    sin_marcas = re.sub(r"\[[^\]]*\]", " ", texto or "")
    t = unicodedata.normalize("NFKD", sin_marcas.casefold()).replace("ñ", "ñ")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[a-zñ0-9]+", t)


def _parecidas(a: str, b: str) -> bool:
    return a == b or (len(a) > 2 and len(b) > 2 and SequenceMatcher(None, a, b).ratio() >= PARECIDO_MIN)


def _palabras_oidas(trozos: list[list[float]], textos: list[str], calla: list[list[float]]) -> list[dict]:
    """Cada palabra oída con su tiempo aproximado: el tiempo con voz del trozo se reparte según el largo de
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

        def a_tiempo(x):  # segundos de voz acumulada → segundo del WAV
            for a, b in tramos:
                if x <= b - a + 1e-9:
                    return a + x
                x -= b - a
            return tramos[-1][1]
        for k, p in enumerate(pals):
            oidas.append({"p": p, "ini": a_tiempo(bordes[k] + 1e-6), "fin": a_tiempo(bordes[k + 1] - 1e-6)})
    return oidas


def _emparejar(guion: list[str], oidas: list[str]) -> dict[int, int]:
    """Índice de palabra del guion → índice de palabra oída, en orden. Bloques exactos con difflib y, en los
    huecos entre bloques, palabras parecidas una a una."""
    pares: dict[int, int] = {}
    ga = oa = 0
    for bloque in SequenceMatcher(None, guion, oidas, autojunk=False).get_matching_blocks():
        j = oa
        for i in range(ga, bloque.a):
            for k in range(j, min(bloque.b, j + 3)):
                if _parecidas(guion[i], oidas[k]):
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


def alinear(wav: Path, frases: list[dict], rec=None, transcripcion=None, aviso=None) -> dict:
    """`frases`: [{"id": 1, "hablado": "texto sin marcas"}, …] en el orden del guion (vale también "texto":
    se le quitan las marcas). `rec`: reconocedor de Whisper. `transcripcion`: (trozos, textos) ya hechos."""
    wav = Path(wav)
    a = leer(wav)
    dur = len(a) / SR
    calla = silencios(a)
    trozos, textos = transcripcion if transcripcion is not None else transcribir(wav, rec, aviso)
    oidas = _palabras_oidas(trozos, textos, calla)

    guion, duena = [], []
    for k, f in enumerate(frases):
        for p in normal(f.get("hablado") or f.get("texto", "")):
            guion.append(p)
            duena.append(k)
    pares = _emparejar(guion, [o["p"] for o in oidas])

    salida = []
    for k, f in enumerate(frases):
        mias = [i for i, d in enumerate(duena) if d == k]
        emparejadas = sorted(pares[i] for i in mias if i in pares)
        cobertura = round(len(emparejadas) / len(mias), 2) if mias else 0.0
        item = {"id": f["id"], "inicio": None, "fin": None, "corte_antes": None, "corte_despues": None,
                "pausa_despues": None, "cobertura": cobertura, "estado": "ok", "avisos": [], "oido": ""}
        if not emparejadas or cobertura < COBERTURA_MIN:
            item["estado"] = "falta"
            item["avisos"].append("No se oye en la grabación." if not emparejadas else
                                  f"Solo se oye el {int(cobertura * 100)} % de la frase.")
            salida.append(item)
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
        item["inicio"], item["fin"] = round(float(oidas[i0]["ini"]), 3), round(float(oidas[i1]["fin"]), 3)
        item["oido"] = " ".join(o["p"] for o in oidas[i0:i1 + 1])
        if cobertura < COBERTURA_OK:
            item["estado"] = "revisar"
            faltan = [guion[i] for i in mias if i not in pares]
            item["avisos"].append(f"Se oye distinto o incompleta ({int(cobertura * 100)} %): no se oye «"
                                  + " ".join(faltan[:8]) + ("…" if len(faltan) > 8 else "") + "».")
        salida.append(item)

    # bordes: el inicio va al final de la pausa más cercana y el fin al comienzo de la siguiente pausa; el
    # corte se hace en medio de esas pausas, así la pausa que dejó la voz se respeta y lo que haya entre dos
    # frases (una repetición, un ruido) queda fuera de ambas
    con_tiempo = [x for x in salida if x["inicio"] is not None]
    for x in con_tiempo:
        c = _pausa_cercana(x["inicio"], calla, 1)
        if c and c[1] < x["fin"]:
            x["inicio"], x["_antes"] = round(c[1], 3), c
        c = _pausa_cercana(x["fin"], calla, 0)
        if c and c[0] > x["inicio"]:
            x["fin"], x["_despues"] = round(c[0], 3), c
    for n, x in enumerate(con_tiempo):
        sig = con_tiempo[n + 1] if n + 1 < len(con_tiempo) else None
        if sig is not None and sig["inicio"] <= x["fin"]:  # se pisan: la voz no dejó pausa entre ellas
            medio = round((x["fin"] + sig["inicio"]) / 2, 3)
            x["fin"], sig["inicio"] = medio, medio
            x.pop("_despues", None)
            sig.pop("_antes", None)
            x["avisos"].append("Sin pausa con la frase siguiente: revisa que el corte no se coma una sílaba.")
            if x["estado"] == "ok":
                x["estado"] = "revisar"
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

    # palabras oídas que no son de ninguna frase: repeticiones o texto de más
    usadas = set(pares.values())
    sobrantes, racha = [], []
    for j in range(len(oidas) + 1):
        if j < len(oidas) and j not in usadas:
            racha.append(j)
            continue
        if len(racha) >= SOBRANTE_MIN_PALABRAS:
            palabras = [oidas[r]["p"] for r in racha]
            item = {"inicio": round(float(oidas[racha[0]]["ini"]), 3), "fin": round(float(oidas[racha[-1]]["fin"]), 3),
                    "texto": " ".join(palabras), "aviso": "Se oye algo que no está en el guion."}
            for x, f in zip(salida, frases):
                if SequenceMatcher(None, normal(f.get("hablado") or f.get("texto", "")), palabras).ratio() >= 0.6:
                    item["aviso"], item["repite"] = f"Repite la frase {f['id']}.", f["id"]
                    if x["estado"] == "ok":
                        x["estado"] = "revisar"
                    x["avisos"].append("La voz la dijo dos veces: se usa la primera.")
                    break
            sobrantes.append(item)
        racha = []

    for x in salida:  # la «pausa larga» que en realidad es una repetición ya tiene su aviso
        if any(x["fin"] is not None and x["fin"] <= sb["inicio"] and x["pausa_despues"] is not None
               and sb["fin"] <= x["fin"] + x["pausa_despues"] + 0.3 for sb in sobrantes):
            x["avisos"] = [a for a in x["avisos"] if not a.startswith("Pausa larga")]

    cuenta = {e: sum(x["estado"] == e for x in salida) for e in ("ok", "revisar", "falta")}
    return {"version": VERSION, "wav": wav.name, "sha256": huella(wav), "duracion": round(dur, 3),
            "frases": salida, "sobrantes": sobrantes, "resumen": cuenta}


def cortar(wav: Path, resultado: dict, carpeta: Path) -> list[Path]:
    """Un WAV por frase ({id:03d}.wav, como la voz del motor normal) entre corte_antes y corte_despues, con
    fundidos de 10 ms para que no suene un clic. Las frases que faltan no se escriben."""
    if resultado.get("sha256") != huella(Path(wav)):
        raise ValueError("La grabación cambió desde que se alineó: vuelve a alinearla.")
    carpeta.mkdir(parents=True, exist_ok=True)
    hechos = []
    for x in resultado["frases"]:
        if x["corte_antes"] is None:
            continue
        destino = carpeta / f"{x['id']:03d}.wav"
        dur = x["corte_despues"] - x["corte_antes"]
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{x['corte_antes']:.3f}", "-t", f"{dur:.3f}",
                        "-i", str(wav), "-af", f"afade=t=in:d=0.01,afade=t=out:st={max(0.0, dur - 0.01):.3f}:d=0.01",
                        "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(destino)], check=True)
        hechos.append(destino)
    return hechos


def guardar(resultado: dict, destino: Path) -> None:
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
