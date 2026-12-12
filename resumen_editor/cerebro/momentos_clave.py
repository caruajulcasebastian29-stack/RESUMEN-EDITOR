"""Momentos clave: qué toma mostrar cuando el mapache dice una acción, cuándo aguantar una reacción y cuándo
dejar que el mapache entre a rematar.

Para cada frase del guion busca, dentro de sus segundos de evidencia (`fuente`/`fuentes`), la toma que mejor
respalda lo que se dice. Usa lo que ya midió el análisis del proyecto (entender/):
  - imagen.json   qué muestra cada toma (descripción, personajes, emoción)
  - tomas.json    dónde empieza y termina cada toma
  - mapa.json     quiénes son los personajes y cómo se ven («Tessa» → «mujer rubia»), y los hechos clave
  - sonidos.json  golpes, disparos, gritos… (el sonido marca el instante de la acción)
  - origen.mp4    si está, se mide dónde se mueve más la imagen dentro de la toma (el instante de la acción)

Tres tratamientos:
  - accion            la frase dice una acción física («abre la puerta», «le dispara»): se propone una marca
                      {inicio, fin, voz} (el formato de `Frase.ancla`) para que la acción se vea justo cuando
                      la voz dice el verbo.
  - aguantar_reaccion una cara que reacciona (risa, susto, llanto): se propone la toma y cuánto aguantarla.
  - remate_mapache    la frase es un comentario o un chiste del narrador, no un hecho de la película: entra el
                      mapache con [gesto: …], sin pasarse de las apariciones por minuto.

Nada se aplica solo: todo va «por_confirmar» con su motivo y su evidencia. Si la evidencia no alcanza, se dice
(`evidencia_insuficiente: true`) y no se propone marca. El formato está en docs/24-contrato-momentos-clave.md;
lo que lee el editor, en docs/23-cortes-por-frase.md (entender/cortes-propuestos.json).
"""
from __future__ import annotations

import json
import re
import subprocess
import unicodedata
from pathlib import Path

import numpy as np

VERSION = 1
NO_PELICULA = {"pantalla_negra", "autopromocion", "tarjeta_texto", "otro", "personaje_del_canal",
               "meme_o_inserto"}
ANTES_S = 0.3        # la acción se muestra desde un poco antes del instante, para que se entienda
DESPUES_S = 0.9      # y hasta un poco después
AGUANTAR_S = (1.6, 2.6)
REMATES_POR_MINUTO = 3

# verbo (raíz, sin tildes) → (tratamiento, sonidos que lo confirman, palabras de la imagen que lo confirman)
VERBOS = [
    (r"abr(e|i|ia|en|ir)$|abrio$", "accion", {"pasos_puerta", "golpe"}, {"puerta", "abiert", "ventana", "caja"}),
    (r"cierr|cerr(o|aba|ar)$", "accion", {"pasos_puerta", "golpe"}, {"puerta", "cerrad"}),
    (r"golpe|pate|punet|abofete|cachete|pega$|pego$", "accion", {"golpe"}, {"golpe", "puno", "pelea", "lucha"}),
    (r"dispar|balea", "accion", {"disparo_o_explosion"}, {"arma", "pistola", "rifle", "dispar"}),
    (r"explot|estall", "accion", {"disparo_o_explosion"}, {"explosion", "fuego", "humo"}),
    (r"cae$|caen$|cayo$|cayeron$|tropiez|tropez|resbal", "accion", {"golpe"}, {"suelo", "cae", "caid"}),
    (r"empuj|lanz|arroj", "accion", {"golpe", "vidrio"}, {"empuj", "lanz"}),
    (r"romp|quiebr|destroz", "accion", {"vidrio", "golpe"}, {"roto", "vidrio", "pedazo"}),
    (r"choc|atropell|estrell", "accion", {"golpe", "auto", "vidrio"}, {"auto", "coche", "carro", "choque"}),
    (r"bes(a|o|an|aron)$|beso$", "accion", set(), {"beso", "besa", "labio"}),
    (r"abraz", "accion", set(), {"abraz"}),
    (r"corr(e|io|en|ieron)$|huy(e|o|en)$|escap|persig", "accion", {"pasos_puerta"}, {"corr", "carrera", "huy"}),
    (r"salt(a|o|an)$", "accion", set(), {"salt"}),
    (r"agarr|atrap|sujet|apunal|ahorc|estrangul|muerd|mordi", "accion", {"grito", "golpe"},
     {"agarr", "cuello", "forceje"}),
    (r"mat(a|o|an|aron)$|asesin", "accion", {"disparo_o_explosion", "grito", "golpe"}, {"muert", "sangre", "cuerpo"}),
    (r"vomit", "accion", set(), {"vomit"}),
    (r"grit(a|o|an)$", "aguantar_reaccion", {"grito"}, {"grit", "boca abierta"}),
    (r"llor", "aguantar_reaccion", {"llanto"}, {"llor", "lagrim", "triste"}),
    (r"(rie|rien|rio|rieron)$|carcaj", "aguantar_reaccion", {"risa"}, {"rie", "sonri", "risa"}),
    (r"asust|sorprend|impact|horroriz|espant", "aguantar_reaccion", {"grito"},
     {"sorprend", "asust", "miedo", "shock", "boca abierta", "ojos abiertos"}),
]
CARA = {"rostro", "cara", "expresion", "mira", "mirada", "ojos", "sonri", "primer plano", "llor", "sorprend",
        "asust", "boca"}
# un comentario del narrador (no un hecho de la película): candidato a remate del mapache
COMENTARIO = re.compile(r"(\bobvio\b|\bclaro que\b|\bni modo\b|\bpobre\b|\bjaja|\bxd\b|"
                        r"\bque (tonto|bruto|asco|verguenza)\b|\bse (lo|la) merec|\bmuy listo\b|\bgenio\b|"
                        r"\bque (podria|puede) salir mal\b|\bspoiler\b|\bnadie se lo esperaba\b)")
# usos figurados: el verbo está, pero no hay acción que mostrar
FIGURADO = re.compile(r"agarr\w* (una |un |mucha |mas )?(\w+ )?(confianza|carino|valor|fuerza|alergia|miedo|odio|cari)|"
                      r"(romp|parti)\w* (el|su|le el) corazon|se (le )?abr\w* (el|su) corazon|"
                      r"corr\w* (el|un) (riesgo|rumor)|mat\w* (el|de) (tiempo|risa|aburrimiento|hambre)|"
                      r"explot\w* de (risa|rabia|celos)|cae (bien|mal|gordo)|cay\w* (bien|mal|gordo|en cuenta)|"
                      r"tom\w* (la|una) decision|se muere de|lanz\w* (una|un) (indirecta|mirada|pregunta)")
# la acción no ocurre (o no se sabe si ocurre): no se marca
NIEGA = re.compile(r"\b(no|nunca|jamas|ni|sin|casi|intenta|intento|trata de|trato de|quiere|queria|piensa|pensaba|"
                   r"iba a|va a|a punto de|si|evita|evito|se niega a|deja de|dejo de)\b")
VACIAS = set("""a al algo ante antes aqui asi aun bien cada como con contra cual cuando de del desde donde dos
el ella ellas ellos en entre era eran es esa ese eso esta este esto estaba fue fueron ha habia hace hacia
hasta la las le les lo los luego mas me mi mientras muy nada ni no nos o otra otro para pero poco por porque
que quien se ser si sin sobre su sus tambien tan tanto te tenia todo todos tras tu un una uno unos y ya yo
entonces despues dijo dice decia tiene hacer queria quiere iba van va estan parece parecia
aunque hombre mujer persona personas chico chica escena imagen toma video frente momento lugar fondo""".split())


# ---------------------------------------------------------------- texto
def _plano(t: str) -> str:
    t = unicodedata.normalize("NFKD", (t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _palabras(t: str) -> list[str]:
    return re.findall(r"[a-zñ0-9]+", _plano(t))


def _raices(t: str) -> set[str]:
    return {w[:5] for w in _palabras(t) if len(w) >= 4 and w not in VACIAS}


def _verbo(texto: str):
    """Primera acción o reacción que dice la frase: (tratamiento, sonidos, pistas_imagen, índice de palabra)."""
    ws = _palabras(texto)
    for i, w in enumerate(ws):
        if FIGURADO.match(" ".join(ws[i:i + 5])):
            continue
        for patron, trato, sonidos, pistas in VERBOS:
            if re.match(patron, w):
                return trato, sonidos, pistas, i
    return None


def _aspectos(texto: str, personajes: list[dict]) -> set[str]:
    """Cómo se ven los personajes que nombra la frase («Tessa» → raíces de «mujer rubia de cabello largo»)."""
    plano = _plano(texto)
    salida = set()
    for p in personajes:
        nombre = _plano(p.get("nombre", "")).strip()
        if nombre and re.search(rf"\b{re.escape(nombre)}\b", plano):
            salida |= _raices(p.get("aspecto", ""))
    return salida


# ---------------------------------------------------------------- imagen (opcional)
def _movimiento(video: Path | None, a: float, b: float, fps: int = 10) -> float | None:
    """Segundo (absoluto) de la toma [a, b] donde más cambia la imagen. None si no se puede medir."""
    if video is None or b - a < 0.4 or not Path(video).is_file():
        return None
    try:
        crudo = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}",
                                "-i", str(video), "-vf", f"fps={fps},scale=64:36,format=gray", "-f", "rawvideo",
                                "-"], capture_output=True, check=True).stdout
    except (subprocess.CalledProcessError, OSError):
        return None
    n = len(crudo) // (36 * 64)
    if n < 3:
        return None
    g = np.frombuffer(crudo[: n * 36 * 64], np.uint8).reshape(n, 36, 64).astype(np.int16)
    dif = np.abs(np.diff(g, axis=0)).mean(axis=(1, 2))
    if dif.max() < 4 or dif.max() < 1.8 * np.median(dif):  # sin un pico claro no hay instante
        return None
    return round(a + (int(np.argmax(dif)) + 1) / fps, 2)


# ---------------------------------------------------------------- tiempos de la voz
def _inicio_palabra(texto: str, k: int, dur: float, tiempos: list[float] | None = None) -> float:
    """Segundo de la voz donde empieza la palabra k de texto.split(). Con `tiempos` (final medido de cada
    palabra) se usa eso; si no, se estima por la longitud de las palabras, como cortes._tiempos_de_palabras."""
    ws = texto.split()
    if tiempos and len(tiempos) == len(ws):
        return round(tiempos[k - 1] if k > 0 else 0.0, 2)
    pesos = [len(p) + 1 + (4 if re.search(r"[.!?…]$", p) else 2 if p.endswith(",") else 0) for p in ws]
    return round(dur * sum(pesos[:k]) / max(1, sum(pesos)), 2)


def _indice_en_texto(texto: str, k_plano: int) -> int:
    """Índice en texto.split() de la palabra k de _palabras(texto)."""
    cuenta = 0
    for i, trozo in enumerate(texto.split()):
        n = len(_palabras(trozo))
        if cuenta + n > k_plano:
            return i
        cuenta += n
    return max(0, len(texto.split()) - 1)


# ---------------------------------------------------------------- elegir
def _tomas_en(tomas: list[dict], vistas: dict, tramos) -> list[dict]:
    """Tomas de película que tocan los tramos de evidencia, recortadas a ellos."""
    salida = []
    for t in tomas:
        if vistas.get(t["n"], {}).get("tipo", "pelicula") in NO_PELICULA:
            continue
        for a, b in tramos:
            ini, fin = max(a, t["inicio"]), min(b, t["fin"])
            if fin - ini >= 0.3:
                salida.append({**t, "inicio": ini, "fin": fin, "vista": vistas.get(t["n"], {})})
                break
    return salida


def _protegido(hechos: list[dict], dur: float) -> list[tuple[float, float]]:
    """Tramos que el gancho no puede mostrar: los hechos con importancia 5 y el último cuarto."""
    salida = [(float(h["inicio"]), float(h["fin"])) for h in hechos if h.get("importancia", 0) >= 5]
    if dur:
        salida.append((dur * 0.75, dur))
    return salida


def _sin_protegido(t: dict, protegido: list[tuple[float, float]], minimo: float = 0.4) -> dict | None:
    """La parte de la toma que queda ANTES de cualquier tramo protegido que toque; None si no alcanza."""
    fin = t["fin"]
    for a, b in protegido:
        if a < fin and b > t["inicio"]:
            fin = min(fin, a)
    if fin - t["inicio"] < minimo:
        return None
    return {**t, "fin": fin} if fin < t["fin"] else t


def _puntaje(t: dict, contenido: set[str], aspecto: set[str], pistas: set[str], sonidos_ok: set[str],
             eventos: list[dict]) -> tuple[float, dict]:
    v = t["vista"]
    desc = _plano(" ".join([v.get("descripcion", ""), " ".join(v.get("personajes") or []), v.get("emocion", "")]))
    raices = _raices(desc)
    coincide = sorted(contenido & raices)
    de_aspecto = sorted(aspecto & raices)
    de_pista = sorted(p for p in pistas if p in desc)
    sonido = next((e for e in eventos if e["tipo"] in sonidos_ok and t["inicio"] - 0.2 <= e["inicio"] < t["fin"]), None)
    puntos = 1.0 * len(coincide) + 0.7 * len(de_aspecto) + 1.5 * len(de_pista) + (2.0 if sonido else 0.0)
    return puntos, {"coincide": coincide, "aspecto": de_aspecto, "pistas_imagen": de_pista,
                    "sonido": {"tipo": sonido["tipo"], "inicio": round(float(sonido["inicio"]), 2)} if sonido else None}


def _confianza(ev: dict, movimiento: float | None) -> str:
    # el movimiento solo dice CUÁNDO pasa algo en la toma, no QUÉ pasa: no cuenta como prueba de la acción
    fuertes = sum([bool(ev["pistas_imagen"]), bool(ev["sonido"])])
    debiles = len(ev["coincide"]) + len(ev["aspecto"])
    if fuertes >= 2 or (fuertes == 1 and debiles >= 2):
        return "alta"
    if fuertes == 1 or debiles >= 2:
        return "media"
    return "baja"


def proponer(frases: list[dict], tomas: list[dict], vistas: list[dict], mapa: dict | None = None,
             sonidos: dict | None = None, video: Path | None = None, dur_pelicula: float | None = None) -> dict:
    """frases: [{"id", "texto" (lo hablado), "fuente", "fuentes", "gancho", "gesto", "dur_voz", "tiempos"?}].
    `tiempos` (opcional) es el final medido de cada palabra de texto.split() en la voz."""
    por_n = {v["n"]: v for v in vistas}
    personajes = (mapa or {}).get("personajes", [])
    hechos = sorted((mapa or {}).get("hechos", []), key=lambda h: h["inicio"])
    eventos = (sonidos or {}).get("eventos", [])
    dur_p = dur_pelicula or (tomas[-1]["fin"] if tomas else 0.0)
    protegido = _protegido(hechos, dur_p)
    salida, remates = [], []
    usadas: set[int] = set()
    for f in frases:
        texto = f.get("texto", "")
        tramos = [tuple(x) for x in (f.get("fuentes") or [f["fuente"]])]
        gancho = bool(f.get("gancho")) or len(tramos) > 1
        dur_voz = float(f.get("dur_voz") or max(1.0, len(texto.split()) / 3.2))
        item = {"id": f["id"], "tratamiento": None, "estado": "por_confirmar", "evidencia_insuficiente": False}
        candidatas = _tomas_en(tomas, por_n, tramos)
        if gancho:
            # se comprueba todo el tramo de la toma, no solo su inicio: si muestra la revelación al final, se
            # conserva la parte anterior si alcanza; si no, se descarta
            quedan, fuera = [], []
            for t in candidatas:
                r = _sin_protegido(t, protegido)
                (quedan if r is not None else fuera).append(r if r is not None else t)
            candidatas = quedan
            if fuera:
                item["descartadas"] = [{"toma": t["n"], "motivo": "Está en el gancho y muestra un momento clave o "
                                                                  "del final: adelantaría la revelación."} for t in fuera]
        verbo = _verbo(texto)
        if verbo:
            trato, sonidos_ok, pistas, k = verbo
            contenido = _raices(texto) - {_palabras(texto)[k][:5]}
            aspecto = _aspectos(texto, personajes)
            if trato == "aguantar_reaccion":
                pistas = pistas | CARA
            mejores = sorted(((*_puntaje(t, contenido, aspecto, pistas, sonidos_ok, eventos), t) for t in candidatas),
                             key=lambda x: (-(x[0] - (1.0 if x[2]["n"] in usadas else 0.0)), x[2]["inicio"]))
            k_txt = _indice_en_texto(texto, k)
            palabra = texto.split()[k_txt].strip(",.;:¡!¿?…«»\"")
            if mejores and mejores[0][0] > 0:
                _, ev, t = mejores[0]
                instante = ev["sonido"]["inicio"] if ev["sonido"] else None
                mov = _movimiento(video, t["inicio"], t["fin"]) if instante is None else None
                if instante is None:
                    instante = mov
                conf = _confianza(ev, mov)
                tiempos = f.get("tiempos")
                medida = bool(tiempos) and len(tiempos) == len(texto.split())  # una lista incompleta no vale
                voz = _inicio_palabra(texto, k_txt, dur_voz, tiempos if medida else None)
                # sin una pista propia de la acción (imagen o sonido) las palabras sueltas no bastan
                # para marcar el instante: «agarrándole confianza» no es agarrar a alguien
                if trato == "accion" and not (ev["pistas_imagen"] or ev["sonido"]):
                    conf = "baja"
                avisos = []
                # «Ana no abre la puerta», «intenta abrirla», «si la abre…»: la acción no ocurre o no se sabe
                antes = " ".join(_palabras(texto)[max(0, k - 4):k])
                if NIEGA.search(antes):
                    conf = "baja"
                    avisos.append("La frase niega o condiciona la acción: no se marca.")
                # quién la hace: si la frase nombra a un personaje y la toma no muestra a nadie que se le parezca,
                # puerta + ruido son un candidato, no una prueba de que fue él o ella
                elif aspecto and not ev["aspecto"] and conf != "baja":
                    conf = "media"
                    avisos.append("La toma no muestra a alguien con el aspecto del personaje que nombra la frase: "
                                  "comprobar quién hace la acción.")
                item.update(tratamiento=trato, palabra=palabra, confianza=conf, evidencia_insuficiente=conf == "baja",
                            toma={"n": t["n"], "inicio": round(t["inicio"], 2), "fin": round(t["fin"], 2),
                                  "descripcion": (t["vista"].get("descripcion") or "")[:160]},
                            evidencia={**ev, "movimiento": mov, "voz_estimada": not medida})
                razon = ", ".join(ev["pistas_imagen"] or ev["coincide"] or ev["aspecto"])
                if trato == "accion":
                    centro = instante if instante is not None else t["inicio"] + (t["fin"] - t["inicio"]) * 0.35
                    # el INSTANTE (el golpe) cae justo con el verbo; el intervalo protegido empieza un poco antes,
                    # así que su `voz` va adelantada lo mismo (sin pasar del inicio de la voz)
                    previo = min(ANTES_S, centro - t["inicio"], voz)
                    ini = centro - previo
                    fin = min(t["fin"], max(centro + DESPUES_S, ini + 0.4))
                    voz_ini = round(voz - previo, 2)
                    # cortes.Elector._elegir_ancla exige hoy que toda la frase salga de una sola toma
                    desde = ini - voz_ini
                    fin = min(fin, desde + dur_voz)  # la acción protegida no puede pasar del final de la voz
                    cabe = t["inicio"] - 1e-6 <= desde and desde + dur_voz <= t["fin"] + 1e-6
                    item.update(instante={"pelicula": round(centro, 2), "voz": voz,
                                          "medido": instante is not None},
                                ancla=None if conf == "baja" else {"inicio": round(ini, 2), "fin": round(fin, 2),
                                                                     "voz": voz_ini},
                                cabe_en_una_toma=cabe,
                                motivo=f"La voz dice «{palabra}» a los {voz:.1f} s y la toma {t['n']} lo muestra"
                                       + (f" ({razon})" if razon else "")
                                       + (f"; se oye {ev['sonido']['tipo'].replace('_', ' ')} a los "
                                          f"{ev['sonido']['inicio']:.1f} s" if ev["sonido"] else "")
                                       + ". La acción entra justo con el verbo.")
                    if not cabe and conf != "baja":
                        avisos.append("Con la marca, toda la frase tiene que salir de esta toma y no cabe: hace falta "
                                      "que el montaje permita otras tomas antes y después de la marca, o dividir la "
                                      "frase justo antes del verbo.")
                else:
                    aguantar = min(t["fin"] - t["inicio"], AGUANTAR_S[1])
                    item.update(aguantar_s=round(aguantar, 2), colocar="al_final_de_la_frase",
                                motivo=f"«{palabra}»: la toma {t['n']} muestra la reacción"
                                       + (f" ({razon})" if razon else "")
                                       + ". Se entiende si se le da tiempo: aguantarla al final de la frase en vez "
                                         "de cortar enseguida.")
                    if aguantar < AGUANTAR_S[0]:
                        avisos.append(f"La toma solo dura {aguantar:.1f} s: no alcanza para aguantar la reacción.")
                if avisos:
                    item["aviso"] = " ".join(avisos)
                if not item["evidencia_insuficiente"]:
                    usadas.add(t["n"])
            else:
                item.update(tratamiento=trato, palabra=palabra, confianza="baja", evidencia_insuficiente=True,
                            motivo="Ninguna toma del tramo de evidencia muestra eso según su descripción: revisarlo "
                                   "en la vista previa antes de marcar nada.")
        comentario = bool(COMENTARIO.search(_plano(texto))) or bool(f.get("gesto"))
        if comentario and (item["tratamiento"] in (None, "aguantar_reaccion") or item["evidencia_insuficiente"]):
            item.update(tratamiento="remate_mapache", gesto=f.get("gesto") or "remate", confianza="media",
                        evidencia_insuficiente=False, ancla=None,
                        motivo="Es un comentario del narrador, no un hecho de la película: lo remata el mapache en "
                               "plano completo al final de la frase.")
            remates.append(item)
        if item["tratamiento"] in ("accion", "aguantar_reaccion") and not item["evidencia_insuficiente"]:
            corte = _corte(item, dur_voz, tramos, protegido if gancho else [])
            if corte:
                item["corte"] = corte
            else:
                item["aviso"] = (item.get("aviso", "") + " No hay imagen continua dentro de la evidencia para toda "
                                 "la frase alrededor de este momento: el editor no recibe propuesta.").strip()
        if item["tratamiento"]:
            salida.append(item)
    # el mapache no puede aparecer a cada rato
    minutos = max(1.0, sum(float(f.get("dur_voz") or 3.0) for f in frases) / 60)
    for r in remates[int(REMATES_POR_MINUTO * minutos):]:
        r["estado"] = "omitir"
        r["motivo"] += f" Queda apagado: se pasaría de {REMATES_POR_MINUTO} apariciones por minuto."
    resumen = {k: sum(1 for x in salida if x["tratamiento"] == k)
               for k in ("accion", "aguantar_reaccion", "remate_mapache")}
    resumen["sin_evidencia"] = sum(1 for x in salida if x["evidencia_insuficiente"])
    resumen["anclas"] = sum(1 for x in salida if x.get("ancla"))
    resumen["anclas_que_no_caben"] = sum(1 for x in salida if x.get("ancla") and not x.get("cabe_en_una_toma"))
    return {"version": VERSION, "frases": salida, "resumen": resumen}


# ---------------------------------------------------------------- formato del editor (PR #11)
def _corte(item: dict, dur_voz: float, tramos, protegido) -> list[float] | None:
    """Tramo [inicio, fin] para entender/cortes-propuestos.json: imagen continua que cubre toda la voz.
    Acción: el intervalo protegido cae en su `voz`. Reacción: la cara ocupa los últimos `aguantar_s`."""
    if item["tratamiento"] == "accion":
        if not item.get("ancla"):
            return None
        inicio = item["ancla"]["inicio"] - item["ancla"]["voz"]
    else:
        fin_cara = item["toma"]["inicio"] + item["aguantar_s"]
        inicio = fin_cara - dur_voz
    fin = inicio + dur_voz
    if inicio < 0 or not any(a - 1e-6 <= inicio and fin <= b + 1e-6 for a, b in tramos):
        return None
    if any(a < fin and b > inicio for a, b in protegido):
        return None
    return [round(inicio, 2), round(fin, 2)]


def a_cortes(datos: dict, huella_guion: str) -> dict:
    """Las propuestas visuales en el formato que lee el editor (docs/23-cortes-por-frase.md, PR #11). El remate
    del mapache y la marca de voz van solo en momentos_clave.json hasta que la vista previa sepa mostrarlos."""
    propuestas = []
    for x in datos["frases"]:
        if not x.get("corte") or x["estado"] != "por_confirmar":
            continue
        e = {"id": f"{x['tratamiento']}-{x['id']}", "frase_id": x["id"], "inicio": x["corte"][0],
             "fin": x["corte"][1], "motivo": x["motivo"] + (" " + x["aviso"] if x.get("aviso") else ""),
             "tratamiento": x["tratamiento"], "confianza": x["confianza"]}
        if x.get("ancla"):
            e["ancla_sugerida"] = x["ancla"]
        propuestas.append(e)
    return {"version": 1, "huella_guion": huella_guion, "propuestas": propuestas}


# ---------------------------------------------------------------- proyecto
def para_proyecto(carpeta: Path) -> dict:
    """Arma y guarda momentos_clave.json (informe completo) y entender/cortes-propuestos.json (lo que lee el editor).
    Solo pasa la duración de cada voz: los tiempos por palabra se pasan a proponer() cuando estén verificados
    contra la grabación final; mientras tanto el instante del verbo va marcado como estimado."""
    from .. import guion as guion_mod
    from ..archivos import guardar_json
    carpeta = Path(carpeta)
    ent = carpeta / "entender"

    def leer(r):
        return json.loads(r.read_text(encoding="utf-8")) if r.is_file() else None
    _, fs = guion_mod.cargar(carpeta / "guion.json")
    crudo = {fr.get("id", i): fr for i, fr in enumerate(leer(carpeta / "guion.json").get("frases", []), 1)}
    frases = []
    for f in fs:
        voz = carpeta / f"voz/{f.id:03d}.wav"
        dur = None
        if voz.is_file():
            try:
                dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                            "csv=p=0", str(voz)], capture_output=True, text=True, check=True).stdout)
            except (subprocess.CalledProcessError, ValueError, OSError):
                dur = None
        frases.append({"id": f.id, "texto": f.hablado, "fuente": list(f.fuente), "fuentes": f.fuentes,
                       "gancho": bool(crudo.get(f.id, {}).get("gancho")), "gesto": f.gesto, "dur_voz": dur})
    tomas = (leer(ent / "tomas.json") or {}).get("tomas", [])
    datos = proponer(frases, tomas, leer(ent / "imagen.json") or [], leer(ent / "mapa.json"),
                     leer(ent / "sonidos.json"), carpeta / "origen.mp4")
    guardar_json(carpeta / "momentos_clave.json", datos)
    from ..archivos import huella
    guardar_json(ent / "cortes-propuestos.json", a_cortes(datos, huella(carpeta / "guion.json")))
    return datos
