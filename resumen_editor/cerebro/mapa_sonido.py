"""Mapa de sonido: dónde conviene que se oiga la película y dónde música, ambiente o una pausa.

Trabaja sobre el tiempo del video de origen (los mismos segundos que `fuente` en el guion), con lo que ya
midió el análisis del proyecto:
  - sonidos.json  qué se oye cada segundo en el fondo (sin narración): gritos, golpes, disparos, risas…
                  y el ánimo de la música (modelo CED de AudioSet)
  - palabras.json qué dicen y quién: las líneas de los personajes (no del narrador)
  - fondo.wav     el sonido de la película sin narración, si existe: con él se ubica el golpe exacto (cada
                  50 ms) y se mide cuánto sube el volumen; sin él la evidencia es más débil
  - mapa.json     los hechos de la historia (emoción e importancia), si existen
y, si se le pasa el guion, dice para cada frase qué hacer con el fondo.

Cada propuesta lleva su motivo y su evidencia. Si la evidencia no alcanza, se marca
`evidencia_insuficiente: true` y la mezcla no debe aplicarla sin que alguien la escuche.

Reglas que aplica (las revisa Codex en la mezcla):
  - Un sonido original que importa se deja oír DESPUÉS de la voz de la frase, en una pausa propia; nunca
    encima de la narración (la taparía).
  - En el gancho (frases que mezclan momentos de toda la película) no se deja sonar nada del último cuarto
    ni de un hecho clave: adelantaría la revelación.
  - Donde la película tiene su propia música con el ánimo que pide la escena, se usa esa; si no, música
    nueva con el ánimo del hecho. En suspenso sin música, ambiente de la película y una pausa antes del golpe.

El formato está en docs/22-contrato-mapa-sonido.md; para la mezcla se exporta además al formato de
docs/21-mapa-de-sonido.md (entender/sonido-propuesto.json).
"""
from __future__ import annotations

import json
import subprocess
import unicodedata
from pathlib import Path

import numpy as np

VERSION = 1
SR = 16000
MARCO_S = 0.05

# tipo de sonido → (qué es, por qué dejarlo oír)
CLAVE = {
    "grito": ("un grito", "da el susto o la tensión del momento"),
    "disparo_o_explosion": ("un disparo o una explosión", "marca el golpe de la acción"),
    "golpe": ("un golpe", "remata la acción y se siente el impacto"),
    "vidrio": ("vidrio que se rompe", "subraya el accidente o el ataque"),
    "llanto": ("un llanto", "carga la escena triste"),
    "risa": ("una risa", "acompaña el chiste o la burla"),
    "sirena_o_alarma": ("una sirena o alarma", "avisa del peligro"),
    "aplausos_o_publico": ("aplausos o público", "da la reacción de la gente"),
}
SECUNDARIOS = {"suspiro_o_queja", "efecto_comico", "animal", "auto", "pasos_puerta"}
# sonidos.analizar toma estos grupos de la pista de voces (entender/voz.wav), no del fondo
DE_LA_VOZ = {"grito", "risa", "llanto", "suspiro_o_queja"}
COBERTURA_MIN = 0.5  # parte de la escena que el análisis escuchó de verdad para afirmar «sin música»
DIALOGO_MAX_PALABRAS = 12
DIALOGO_MAX_S = 4.0
DEJAR_SONAR_MAX_S = 3.0
SALTO_FUERTE_DB = 6.0

# emoción del hecho → ánimo de música que le queda (ánimos de sonidos.ANIMO_MUSICA)
ANIMO_PARA = {
    "tension": ["de miedo", "emocionante"], "misterio": ["de miedo"], "miedo": ["de miedo"],
    "suspenso": ["de miedo"], "terror": ["de miedo"], "accion": ["emocionante", "de rabia"],
    "risa": ["graciosa", "alegre"], "humor": ["graciosa", "alegre"], "comedia": ["graciosa", "alegre"],
    "tristeza": ["triste", "tierna"], "drama": ["triste", "tierna"], "romance": ["tierna", "alegre"],
    "alegria": ["alegre", "graciosa"],
}
SUSPENSO = {"tension", "misterio", "miedo", "suspenso", "terror"}
# los videos van a YouTube: una línea de la película con groserías no se deja sonar sin escucharla
GROSERIAS = {"pendejo", "pendeja", "mierda", "puta", "puto", "carajo", "cabron", "cabrona", "joder", "verga",
             "chingada", "chingado", "culero", "imbecil", "idiota", "maldito", "maldita", "estupido", "estupida"}


def _sin_tildes(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", (t or "").lower()) if not unicodedata.combining(c))


def _emocion(h: dict | None) -> str:
    e = _sin_tildes((h or {}).get("emocion", ""))
    return next((k for k in ANIMO_PARA if k in e), e.split(",")[0].strip() if e else "")


# ---------------------------------------------------------------- audio (opcional)
def _niveles(fondo: Path) -> np.ndarray:
    crudo = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(fondo), "-ac", "1", "-ar", str(SR),
                            "-f", "f32le", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(crudo, np.float32)
    n = int(SR * MARCO_S)
    a = a[: len(a) // n * n].reshape(-1, n)
    return 20 * np.log10(np.sqrt((a ** 2).mean(1)) + 1e-7)


def _golpe(db: np.ndarray, ini: float, fin: float) -> tuple[float, float] | None:
    """Instante de mayor subida de volumen dentro de [ini, fin] y cuántos dB sube respecto del segundo previo."""
    a, b = int(round(ini / MARCO_S)), min(len(db), int(round(fin / MARCO_S)) + 1)
    if b - a < 2:
        return None
    tramo = db[a:b]
    k = int(np.argmax(np.diff(tramo))) + 1
    previo = db[max(0, a + k - int(1 / MARCO_S)):a + k]
    base = float(np.median(previo)) if previo.size else float(np.min(tramo))
    pico = float(np.max(tramo[k:k + int(0.5 / MARCO_S)]))
    return round((a + k) * MARCO_S, 2), round(pico - base, 1)


# ---------------------------------------------------------------- momentos
def _confianza(fuerza: float, salto: float | None) -> str:
    if salto is not None:
        if fuerza >= 0.4 and salto >= SALTO_FUERTE_DB:
            return "alta"
        if fuerza >= 0.25 or salto >= SALTO_FUERTE_DB:
            return "media"
        return "baja"
    return "media" if fuerza >= 0.5 else "baja"


def momentos(sonidos: dict, palabras: dict | None, dur: float, db: np.ndarray | None = None,
             db_voz: np.ndarray | None = None) -> list[dict]:
    """db: niveles del fondo (sin voces); db_voz: niveles de la pista de voces. Cada sonido se mide en la pista
    donde lo oyó el análisis: gritos, risas, llanto y quejas en la de voces (sonidos.analizar los toma de ahí)."""
    salida = []
    narrador = [t for t in (palabras or {}).get("tramos", []) if t.get("hablante", "narrador") == "narrador"]
    for e in sonidos.get("eventos", []):
        tipo = e["tipo"]
        if tipo not in CLAVE and tipo not in SECUNDARIOS:
            continue
        pista = "voz" if tipo in DE_LA_VOZ else "fondo"
        niveles = db_voz if pista == "voz" else db
        # en un proyecto, voz.wav también trae al narrador: si habla en ese tramo, la mayor subida de volumen
        # puede ser una sílaba suya y no el grito. Ahí no se mide el pico; se escucha antes de usarlo.
        tapado = pista == "voz" and _solape(e["inicio"], e["fin"], narrador) > 0.2
        g = _golpe(niveles, e["inicio"], e["fin"]) if niveles is not None and not tapado else None
        inicio = g[0] if g else float(e["inicio"])
        salto = g[1] if g else None
        fuerza = float(e.get("fuerza", 0))
        conf = _confianza(fuerza, salto)
        if tipo in SECUNDARIOS and conf == "alta":
            conf = "media"  # útiles, pero rara vez necesarios
        elif tipo in SECUNDARIOS:
            conf = "baja"
        sin_su_pista = pista == "voz" and (niveles is None or tapado)
        if sin_su_pista:
            conf = "baja"  # sin la pista de voces no se puede atribuir el pico: se escucha antes
        que, motivo = CLAVE.get(tipo, (tipo.replace("_", " "), "es sonido de ambiente de la escena"))
        m = {"tipo": "dejar_sonar", "que": tipo, "pista": pista, "inicio": round(inicio, 2),
             "fin": round(min(dur, inicio + min(DEJAR_SONAR_MAX_S, max(0.6, e["fin"] - inicio))), 2),
             "motivo": f"Se oye {que} en la película: {motivo}.",
             "evidencia": {"modelo": round(fuerza, 2), "sube_db": salto, "en_corte": e.get("en_corte"),
                           "fuente": ("voz.wav" if pista == "voz" else "fondo.wav") if g else "sonidos.json"},
             "confianza": conf, "evidencia_insuficiente": conf == "baja"}
        if sin_su_pista:
            m["aviso"] = ("El narrador habla encima: escucharlo antes de usarlo." if tapado else
                          "No está la pista de voces: escucharlo antes de usarlo.")
        salida.append(m)
    for t in (palabras or {}).get("tramos", []):
        if t.get("hablante", "narrador") == "narrador":
            continue
        texto = t.get("texto", "").strip()
        n = len(texto.split())
        if not n or n > DIALOGO_MAX_PALABRAS or t["fin"] - t["inicio"] > DIALOGO_MAX_S or "[…]" in texto:
            continue
        groseria = any(w.strip("¡!¿?.,;:") in GROSERIAS for w in _sin_tildes(texto).split())
        salida.append({
            "tipo": "dejar_sonar", "que": "dialogo", "inicio": round(t["inicio"], 2), "fin": round(t["fin"], 2),
            "texto": texto, "motivo": f"Un personaje dice «{texto}»: es corto y sirve de remate o reacción.",
            "evidencia": {"hablante": t.get("hablante"), "palabras": n, "fuente": "palabras.json"},
            # la separación de hablantes a veces se equivoca: se escucha antes de usar
            "confianza": "baja" if groseria else "media", "evidencia_insuficiente": groseria, "voz_de_pelicula": True,
            "pista": "voz",
            **({"aviso": "Tiene una grosería: escucharla antes de dejarla en un video de YouTube."} if groseria else {})})
    salida.sort(key=lambda m: m["inicio"])
    for i, m in enumerate(salida, 1):
        m["n"] = i
    return salida


# ---------------------------------------------------------------- música y escenas
def musica_original(sonidos: dict, minimo_s: float = 4.0) -> list[dict]:
    """Tramos donde la película (el fondo) ya tiene música con un ánimo claro."""
    salida, actual = [], None
    for s in sonidos.get("por_segundo", []):
        animo = s.get("musica")
        if actual and animo == actual["animo"] and s["t"] <= actual["fin"] + 0.01:
            actual["fin"] = s["t"] + 1
            continue
        if actual and actual["fin"] - actual["inicio"] >= minimo_s:
            salida.append(actual)
        actual = {"inicio": s["t"], "fin": s["t"] + 1, "animo": animo} if animo else None
    if actual and actual["fin"] - actual["inicio"] >= minimo_s:
        salida.append(actual)
    return salida


def _solape(a: float, b: float, tramos) -> float:
    return sum(max(0.0, min(b, t["fin"]) - max(a, t["inicio"])) for t in tramos)


def escenas(hechos: list[dict], musica: list[dict], momentos_: list[dict], sonidos: dict, dur: float) -> list[dict]:
    """Una decisión de fondo por hecho de la historia (o por tramos de 30 s si no hay hechos)."""
    base = hechos or [{"inicio": float(a), "fin": float(min(dur, a + 30.0))} for a in np.arange(0, dur, 30.0)]
    medidos = [{"inicio": s["t"], "fin": s["t"] + 1} for s in sonidos.get("por_segundo", [])]
    con_musica = [{"inicio": s["t"], "fin": s["t"] + 1} for s in sonidos.get("por_segundo", []) if s.get("musica")]
    salida = []
    for h in base:
        a, b = float(h["inicio"]), float(h["fin"])
        emo = _emocion(h)
        quiere = ANIMO_PARA.get(emo, [])
        propia = [m for m in musica if m["animo"] in quiere and _solape(a, b, [m]) >= min(4.0, (b - a) / 2)]
        cobertura = min(1.0, _solape(a, b, medidos) / max(1e-6, b - a))
        musica_en = _solape(a, b, con_musica) / max(1e-6, _solape(a, b, medidos))  # sobre lo escuchado
        item = {"inicio": round(a, 2), "fin": round(b, 2), "emocion": emo or None, "cobertura": round(cobertura, 2),
                "evidencia_insuficiente": False}
        if propia:
            item.update(fondo="musica_original", animo=propia[0]["animo"],
                        motivo=f"La película ya tiene música {propia[0]['animo']} aquí y la escena es de {emo}: "
                               "conviene usar la suya.")
        elif emo in SUSPENSO and cobertura < COBERTURA_MIN:
            # sin escuchar la escena no se puede afirmar que no tenga música: no se propone pausa
            item.update(fondo="musica_nueva", animo=quiere[0], evidencia_insuficiente=True,
                        motivo=f"Escena de {emo}, pero el análisis solo escuchó el {cobertura:.0%} del tramo: no se "
                               "sabe si la película ya tiene música; escucharla antes de decidir ambiente y pausa.")
        elif emo in SUSPENSO and musica_en < 0.3:
            item.update(fondo="ambiente", animo=None, pausa_antes_del_golpe=True,
                        motivo="Escena de suspenso casi sin música en la película: mejor su ambiente bajo la voz "
                               "y una pausa de 0,8 a 1,2 s antes del golpe.")
        elif quiere:
            item.update(fondo="musica_nueva", animo=quiere[0],
                        motivo=f"Escena de {emo} sin música propia que encaje: música nueva {quiere[0]}.")
        else:
            item.update(fondo="musica_nueva", animo=None, evidencia_insuficiente=True,
                        motivo="No se sabe la emoción de este tramo (falta el mapa de la historia o no la dice).")
        item["momentos"] = [m["n"] for m in momentos_ if a <= m["inicio"] < b]
        fuertes = [m for m in momentos_ if a <= m["inicio"] < b and m["confianza"] == "alta"]
        if fuertes:
            item["motivo"] += f" Tiene {len(fuertes)} sonido(s) de la película que conviene dejar oír."
        salida.append(item)
    return salida


# ---------------------------------------------------------------- por frase del guion
def _revela(m: dict, hechos: list[dict], dur: float) -> bool:
    """¿El momento viene de un hecho clave o del último cuarto (posible revelación)?"""
    if m["inicio"] >= dur * 0.75:
        return True
    return any(h.get("importancia", 0) >= 5 and h["inicio"] <= m["inicio"] < h["fin"] for h in hechos)


def por_frase(frases: list[dict], momentos_: list[dict], escenas_: list[dict], hechos: list[dict], dur: float) -> list[dict]:
    """frases: [{"id", "fuente": [a, b], "fuentes": [[a, b], …] o None, "pausa": bool, "gancho": bool}]."""
    orden = {"alta": 0, "media": 1, "baja": 2}
    salida = []
    for f in frases:
        tramos = [tuple(x) for x in (f.get("fuentes") or [f["fuente"]])]
        gancho = bool(f.get("gancho")) or len(tramos) > 1  # la marca del guionista manda
        usar, descartar = [], []
        for m in (m for m in momentos_ if any(a <= m["inicio"] < b for a, b in tramos)):
            if gancho and _revela(m, hechos, dur):
                descartar.append({"n": m["n"], "motivo": "Está en el gancho y viene de un momento clave o del final: "
                                                          "adelantaría la revelación."})
            elif m["evidencia_insuficiente"]:
                descartar.append({"n": m["n"], "motivo": "Evidencia insuficiente: escucharlo antes de usarlo."})
            else:
                usar.append(m)
        usar.sort(key=lambda m: (orden[m["confianza"]], -(m["evidencia"].get("modelo") or 0)))
        centro = sum(a + b for a, b in tramos) / (2 * len(tramos))
        esc = next((e for e in escenas_ if e["inicio"] <= centro < e["fin"]), None)
        item = {"id": f["id"], "fondo": esc["fondo"] if esc else "musica_nueva", "animo": esc.get("animo") if esc else None,
                "dejar_sonar": None, "pausa_despues_s": None, "descartados": descartar,
                "motivo": esc["motivo"] if esc else "", "evidencia_insuficiente": bool(esc and esc["evidencia_insuficiente"])}
        if usar:
            m = usar[0]
            item["dejar_sonar"] = {"n": m["n"], "inicio": m["inicio"], "fin": m["fin"], "que": m["que"],
                                   "colocar": "despues_de_la_voz"}
            item["pausa_despues_s"] = round(m["fin"] - m["inicio"] + 0.2, 2)
            item["motivo"] = m["motivo"] + " Va en una pausa propia después de la voz, para no tapar la frase."
            item["evidencia_insuficiente"] = False
        elif f.get("pausa"):
            item["pausa_despues_s"] = 1.0
            item["motivo"] = ("El guion pide una pausa aquí: dejar respirar la escena con el fondo "
                              + ("de la película." if item["fondo"] != "musica_nueva" else "de música."))
        salida.append(item)
    return salida


# ---------------------------------------------------------------- todo junto
def armar(sonidos: dict | None, palabras: dict | None, dur: float, mapa: dict | None = None,
          fondo: Path | None = None, frases: list[dict] | None = None, voz: Path | None = None) -> dict:
    avisos = []
    if not sonidos:
        avisos.append("No hay análisis de sonidos: no se proponen sonidos de la película.")
        sonidos = {"eventos": [], "por_segundo": []}
    db = _niveles(Path(fondo)) if fondo is not None and Path(fondo).is_file() else None
    if db is None:
        avisos.append("No está el sonido de la película sin narración (fondo.wav): los golpes se ubican al "
                      "segundo y sin medir el volumen.")
    db_voz = _niveles(Path(voz)) if voz is not None and Path(voz).is_file() else None
    if db_voz is None:
        avisos.append("No está la pista de voces de la película (voz.wav): gritos, risas y llanto quedan para "
                      "escuchar antes de usarlos.")
    hechos = sorted((mapa or {}).get("hechos", []), key=lambda h: h["inicio"])
    if not hechos:
        avisos.append("No hay mapa de la historia: las escenas se toman de 30 en 30 s y sin emoción.")
    ms = momentos(sonidos, palabras, dur, db, db_voz)
    mo = musica_original(sonidos)
    es = escenas(hechos, mo, ms, sonidos, dur)
    datos = {"version": VERSION, "duracion": round(dur, 2), "fondo_medido": db is not None,
             "momentos": ms, "musica_original": mo, "escenas": es, "avisos": avisos}
    if frases is not None:
        datos["frases"] = por_frase(frases, ms, es, hechos, dur)
    return datos


# ---------------------------------------------------------------- formato de la mezcla (PR #9)
def _a_pelicula(t: float, clips: list[dict] | None) -> tuple[float, int | None] | None:
    """Segundo del resumen → segundo de la película (paquete de Labs). Sin clips, es el mismo segundo."""
    if not clips:
        return t, None
    for k, c in enumerate(clips):
        if c["inicio"] <= t < c["fin"] and not c.get("congelado"):
            return c["pelicula"][0] + t - c["inicio"], k
    return None


def _tramos(a: float, b: float, clips: list[dict] | None) -> list[tuple[float, float]]:
    """[a, b] del resumen → tramos de la película. Si cruza un empalme de Labs, un tramo por clip (los congelados
    no tienen sonido propio y se saltan)."""
    if not clips:
        return [(a, b)]
    salida = []
    for c in clips:
        x, y = max(a, c["inicio"]), min(b, c["fin"])
        if y > x and not c.get("congelado"):
            salida.append((c["pelicula"][0] + x - c["inicio"], c["pelicula"][0] + y - c["inicio"]))
    return salida


def a_propuesta(datos: dict, huella: str, clips: list[dict] | None = None) -> dict:
    """El mapa en el formato que importa la mezcla (entender/sonido-propuesto.json, docs/21-mapa-de-sonido.md).
    Todo va como «por_confirmar»; lo que tiene evidencia insuficiente va como «omitir», para escucharlo y
    activarlo a mano si sirve."""
    eventos = []

    def poner(clave, pista, a, b, motivo, estado="por_confirmar", **extra):
        partes = [t for t in _tramos(a, b, clips) if t[1] - t[0] >= 0.2]
        for i, t in enumerate(partes, 1):
            nota = f" Cruza un empalme del resumen: parte {i} de {len(partes)}." if len(partes) > 1 else ""
            eventos.append({"id": clave + (f"-{i}" if len(partes) > 1 else ""), "pista": pista,
                            "inicio": round(t[0], 3), "fin": round(t[1], 3), "motivo": motivo + nota,
                            "estado": estado, **extra})
    # a qué frase va cada sonido elegido: la mezcla lo coloca en la pausa después de esa voz
    destino = {f["dejar_sonar"]["n"]: f["id"] for f in datos.get("frases", []) if f.get("dejar_sonar")}
    for m in datos["momentos"]:
        conf = f" (confianza {m['confianza']})"
        extra = {"pista_pelicula": m.get("pista", "fondo")}
        if m["n"] in destino:
            extra.update(frase=destino[m["n"]], colocar="despues_de_la_voz")
        poner(f"m{m['n']}-{m['que']}", "original", m["inicio"], m["fin"],
              m["motivo"] + conf + (" " + m["aviso"] if m.get("aviso") else ""),
              "omitir" if m["evidencia_insuficiente"] else "por_confirmar", **extra)
    por_n = {m["n"]: m for m in datos["momentos"]}
    for k, e in enumerate(datos["escenas"], 1):
        if e["evidencia_insuficiente"]:
            continue
        pista = {"musica_original": "original", "musica_nueva": "musica", "ambiente": "ambiente"}[e["fondo"]]
        poner(f"e{k}-{e['fondo']}", pista, e["inicio"], e["fin"],
              e["motivo"] + (f" Ánimo: {e['animo']}." if e.get("animo") else ""))
        if e.get("pausa_antes_del_golpe"):
            golpes = [por_n[n] for n in e["momentos"] if not por_n[n]["evidencia_insuficiente"]]
            if golpes:
                g = golpes[0]["inicio"]
                poner(f"e{k}-pausa", "pausa", max(e["inicio"], g - 1.0), g,
                      "Silencio de música y ambiente justo antes del golpe, para que el susto se sienta.")
    return {"version": 1, "huella": huella, "eventos": eventos}


def para_proyecto(carpeta: Path, aviso=None) -> dict:
    """Arma y guarda mapa_sonido.json para un proyecto ya entendido (y con guion, si lo tiene)."""
    from .. import guion as guion_mod
    from ..archivos import guardar_json
    carpeta = Path(carpeta)
    ent = carpeta / "entender"

    def leer(r):
        return json.loads(r.read_text(encoding="utf-8")) if r.is_file() else None
    palabras, mapa = leer(ent / "palabras.json"), leer(ent / "mapa.json")
    tomas = (leer(ent / "tomas.json") or {}).get("tomas") or [{"fin": 0.0}]
    dur = float(tomas[-1]["fin"])
    sonidos = leer(ent / "sonidos.json")
    if sonidos is None and (ent / "musica.wav").is_file():
        # el análisis del proyecto no escucha los sonidos: se hace aquí, sobre el fondo ya separado
        from . import sonidos as S
        try:
            sonidos = S.analizar(carpeta / "origen.mp4", ent, tomas, dur, aviso)
        except Exception as e:  # sin el modelo de sonidos, el mapa sale igual, con evidencia insuficiente
            from ..proyecto import Cancelado
            if isinstance(e, Cancelado):
                raise  # Jhon pulsó «Detener»: no se guarda nada y queda el último mapa completo
            sonidos = None
            print(f"[aviso] mapa de sonido sin etiquetas de sonido: {e!r}", flush=True)
    frases = None
    if (carpeta / "guion.json").is_file():
        _, fs = guion_mod.cargar(carpeta / "guion.json")
        # la marca «gancho» la escribe el guionista en el JSON y Frase no la guarda: se lee aparte
        crudo = leer(carpeta / "guion.json").get("frases", [])
        ganchos = {fr.get("id", i) for i, fr in enumerate(crudo, 1) if fr.get("gancho")}
        frases = [{"id": f.id, "fuente": list(f.fuente), "fuentes": f.fuentes, "pausa": f.pausa,
                   "gancho": f.id in ganchos} for f in fs]
    fondo = carpeta / "fondo.wav" if (carpeta / "fondo.wav").is_file() else ent / "musica.wav"
    datos = armar(sonidos, palabras, dur, mapa, fondo, frases, ent / "voz.wav")
    guardar_json(carpeta / "mapa_sonido.json", datos)
    # la misma propuesta en el formato que importa la mezcla; la huella es la que pide mezcla.fuente()
    from ..archivos import huella
    labs = carpeta / "paquete-labs.json"
    clips = leer(labs)["clips"] if labs.is_file() else None
    origen = carpeta / "origen.mp4"
    if labs.is_file() or origen.is_file():
        guardar_json(ent / "sonido-propuesto.json", a_propuesta(datos, huella(labs if clips else origen), clips))
    return datos
