"""Tarjetas: el título, los rótulos de personajes y las tarjetas de lugar o salto de tiempo.

Para cada una dice en qué frase y en qué segundo de su voz entra, cuánto dura, qué aporta y con qué
evidencia. Antes de proponerla revisa:
  - que no adelante una revelación: el rótulo de un personaje que aparece recién en el giro final no se pone,
    y el rótulo solo dice el nombre, nunca el papel («el asesino»);
  - que no tape una acción protegida (la marca de momentos_clave) ni el plano completo del mapache: si choca,
    la corre antes o después dentro de la voz; si no cabe, la deja para revisar;
  - que no se amontonen: el gancho no lleva rótulos ni tarjetas, y entre dos tarjetas hay al menos 4 s.

Usa el guion, `entender/mapa.json` (personajes con nombre, aspecto y papel; hechos con importancia),
`entender/tomas.json` e `imagen.json` (para comprobar que el personaje se ve cuando se le nombra) y, si
existe, `momentos_clave.json`. Las duraciones siguen `estilo/montaje.json`.

Nada se aplica solo: cada tarjeta va «por_confirmar» con su motivo, y trae la marca del guion que la produce
(«[rotulo: Tessa]»). El formato está en docs/25-contrato-tarjetas.md.
"""
from __future__ import annotations

import json
import re
import subprocess
import unicodedata
from pathlib import Path

VERSION = 1
SEPARACION_S = 4.0
DURACION = {"titulo": 2.5, "rotulo": 2.0, "tarjeta_lugar": 2.0, "tarjeta_tiempo": 1.6}
POSICION = {"titulo": "centro", "rotulo": "abajo_izquierda", "tarjeta_lugar": "centro", "tarjeta_tiempo": "centro"}
MARCA = {"rotulo": "rotulo", "tarjeta_lugar": "lugar", "tarjeta_tiempo": "tarjeta"}
MIN_S = 1.0
CHICO_CADA_S = 120.0  # un salto corto («al día siguiente», «esa noche») merece tarjeta como mucho cada 2 min

# saltos de tiempo claros (no «luego» ni «después» sueltos, que salen en cada frase)
_NUM = (r"(un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|veinte|treinta|cuarenta|cincuenta|unos|unas|"
        r"varios|varias|muchos|muchas|algunos|algunas|\d+)")
SALTOS = [
    (rf"\b{_NUM} (anos?|meses|mes|semanas?|dias|horas|decadas?) (despues|mas tarde|antes)\b", None),
    (r"\bal (dia|ano|mes) siguiente\b", None),
    (r"\ba la manana siguiente\b", "A LA MAÑANA SIGUIENTE"),
    (r"\bal otro dia\b", "AL DÍA SIGUIENTE"),
    (r"\btiempo despues\b", "TIEMPO DESPUÉS"),
    (r"\besa (misma )?noche\b", "ESA NOCHE"),
    (r"\bmientras tanto\b", "MIENTRAS TANTO"),
    (r"\b(anos|meses|semanas|dias) (despues|mas tarde|antes)\b", None),
]
TILDES = {"anos": "años", "ano": "año", "despues": "después", "mas": "más", "dias": "días", "dia": "día",
          "manana": "mañana", "decadas": "décadas", "decada": "década"}
# llegar o ir a un lugar: la tarjeta de lugar ayuda cuando cambia el sitio
MUEVE = re.compile(r"\b(llega|llegan|llego|llegaron|viaja|viajan|viajo|viajaron|se muda|se mudan|se mudo|"
                   r"se mudaron|regresa|regresan|regreso|vuelve|vuelven|volvio|huye|huyen|huyo) "
                   r"(a|al|hasta|hacia) ((la|el|los|las) )?(ciudad de |pueblo de )?")
LUGARES = {"universidad", "hospital", "escuela", "colegio", "carcel", "prision", "iglesia", "bosque", "playa",
           "aeropuerto", "oficina", "campamento", "isla", "granja", "comisaria", "mansion", "hotel", "pueblo",
           "ciudad", "laboratorio", "base"}


def _plano(t: str) -> str:
    """Minúsculas sin tildes. Mide lo mismo que el texto original (cada letra con tilde queda en una letra)."""
    t = unicodedata.normalize("NFKD", (t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _raices(t: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-zñ0-9]+", _plano(t)) if len(w) >= 4}


def _tildes(texto: str) -> str:
    return " ".join(TILDES.get(w, w) for w in texto.split())


def _voz_en(texto: str, pos: int, dur: float, tiempos: list[float] | None = None) -> float:
    """Segundo de la voz donde empieza la palabra que está en la posición `pos` del texto."""
    ws = texto.split()
    k = len(texto[:pos].split())
    if tiempos and len(tiempos) == len(ws):
        return round(tiempos[k - 1] if k > 0 else 0.0, 2)
    pesos = [len(p) + 1 + (4 if re.search(r"[.!?…]$", p) else 2 if p.endswith(",") else 0) for p in ws]
    return round(dur * sum(pesos[:k]) / max(1, sum(pesos)), 2)


# ---------------------------------------------------------------- qué proponer
def _salto(texto: str):
    """(posición, texto de la tarjeta, ¿salto grande?). Grande: años, meses, semanas, décadas."""
    p = _plano(texto)
    for patron, fijo in SALTOS:
        m = re.search(patron, p)
        if m:
            grande = bool(re.search(r"anos?|meses|mes|semanas?|decadas?", m.group(0))) and "siguiente" not in m.group(0)
            return m.start(), (fijo or _tildes(m.group(0)).upper()), grande
    return None


def _lugar(texto: str, personajes: set[str]):
    p = _plano(texto)
    m = MUEVE.search(p)
    if not m:
        return None
    resto = texto[m.end():]
    nombre = re.match(r"([A-ZÁÉÍÓÚÑ][\wáéíóúñ]+(?: (?:de |del |la |los )?[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+)*)", resto)
    if nombre and _plano(nombre.group(1)) not in personajes:
        return m.end(), nombre.group(1).upper(), "alta"
    generico = re.match(r"([a-záéíóúñ]+)", resto)
    if generico and _plano(generico.group(1)) in LUGARES:
        articulo = re.search(r"(la|el|los|las) $", p[:m.end()])
        return m.end(), (((articulo.group(1) + " ") if articulo else "") + generico.group(1)).upper(), "media"
    return None


def _protegidos(frase_id, momentos: dict | None, dur: float, gesto: str | None) -> list[tuple[float, float, str]]:
    """Tramos de la voz de la frase que una tarjeta no debe tapar."""
    salida = []
    for x in (momentos or {}).get("frases", []):
        if x.get("id") == frase_id and x.get("ancla") and x.get("estado") != "omitir":
            a = x["ancla"]
            salida.append((a["voz"], a["voz"] + (a["fin"] - a["inicio"]), "la acción protegida"))
    if gesto:  # el mapache entra al final de la frase (montaje.montar_frase)
        largo = min(dur, 3.0, max(1.2, dur * 0.45))
        salida.append((max(0.0, dur - largo), dur, "el plano del mapache"))
    return salida


def _ubicar(entra: float, dura: float, dur: float, protegidos) -> tuple[float, float, str | None]:
    """Corre la tarjeta para que no tape nada; devuelve (entra, dura, aviso)."""
    dura = min(dura, dur)
    entra = max(0.0, min(entra, dur - dura))

    def choca(e, d):
        return next((p for p in protegidos if e < p[1] and e + d > p[0]), None)
    p = choca(entra, dura)
    if not p:
        return round(entra, 2), round(dura, 2), None
    for e in (p[1], p[0] - dura, 0.0):
        for d in (dura, max(MIN_S, dura * 0.7)):
            if 0 <= e and e + d <= dur + 1e-6 and not choca(e, d):
                return round(e, 2), round(d, 2), f"Se corrió para no tapar {p[2]}."
    return round(entra, 2), round(dura, 2), f"Tapa {p[2]} y no hay otro hueco en la frase: revisarla."


def proponer(frases: list[dict], mapa: dict | None = None, tomas: list[dict] | None = None,
             vistas: list[dict] | None = None, momentos: dict | None = None, titulo: str | None = None,
             dur_pelicula: float | None = None) -> dict:
    """frases: [{"id", "texto" (lo hablado), "fuente", "fuentes", "gancho", "gesto", "dur_voz", "tiempos"?,
    "rotulo"?, "lugar"?, "tarjeta"? (lo que el guion ya trae)}]."""
    mapa = mapa or {}
    personajes = [p for p in mapa.get("personajes", []) if p.get("nombre")]
    hechos = mapa.get("hechos", [])
    por_n = {v["n"]: v for v in (vistas or [])}
    tomas = tomas or []
    dur_p = dur_pelicula or (tomas[-1]["fin"] if tomas else 0.0)
    nombres = {_plano(p["nombre"]) for p in personajes}
    if titulo is None:
        titulo = (mapa.get("pelicula") or {}).get("titulo_probable", "")
    tarjetas, descartes = [], []
    presentados = {_plano(f["rotulo"]) for f in frases if f.get("rotulo")}
    reloj, ultima = 0.0, -1e9  # segundos de la voz completa, para separar las tarjetas
    ultimo_chico = -1e9
    menciones = {p["nombre"]: sum(bool(re.search(rf"\b{re.escape(_plano(p['nombre']))}\b", _plano(f.get("texto", ""))))
                                  for f in frases) for p in personajes}

    def dur_de(f):
        return float(f.get("dur_voz") or max(1.0, len(f.get("texto", "").split()) / 3.2))

    def poner(f, tipo, texto, entra, motivo, evidencia, confianza="media", descartar=True) -> bool:
        nonlocal ultima
        dur = dur_de(f)
        protegidos = _protegidos(f["id"], momentos, dur, f.get("gesto"))
        if reloj + entra - ultima < SEPARACION_S:
            entra = ultima + SEPARACION_S - reloj  # se intenta más tarde en la misma frase
        entra, dura, aviso = _ubicar(entra, DURACION[tipo], dur, protegidos)
        if reloj + entra - ultima < SEPARACION_S - 1e-6:
            if descartar:
                descartes.append({"tipo": tipo, "texto": texto, "frase_id": f["id"],
                                  "motivo": f"Quedaría a menos de {SEPARACION_S:.0f} s de la tarjeta anterior."})
            return False
        t = {"id": f"{tipo}-{f['id']}", "tipo": tipo, "texto": texto, "frase_id": f["id"], "entra_s": entra,
             "dura_s": dura, "posicion": POSICION[tipo], "motivo": motivo, "evidencia": evidencia,
             "confianza": confianza, "estado": "por_confirmar"}
        if tipo in MARCA:
            t["marca"] = f"[{MARCA[tipo]}: {texto}]"
        if aviso:
            t["aviso"] = aviso
            if aviso.startswith("Tapa"):
                t["estado"] = "revisar"
        tarjetas.append(t)
        ultima = reloj + entra + dura
        return True

    def es_gancho(f):
        return bool(f.get("gancho")) or len(f.get("fuentes") or []) > 1
    primera = next((f for f in frases if not es_gancho(f)), None)
    for f in frases:
        texto = f.get("texto", "")
        dur = dur_de(f)
        if es_gancho(f):
            reloj += dur
            continue
        # título: al terminar el gancho, cuando empieza la historia
        if f is primera:
            if titulo:
                poner(f, "titulo", titulo.upper(), 0.0, "Abre la historia apenas termina el gancho, para que se sepa "
                      "qué película es.", {"fuente": "mapa.json · pelicula.titulo_probable"}, "alta")
            else:
                descartes.append({"tipo": "titulo", "frase_id": f["id"],
                                  "motivo": "No se sabe el título de la película (mapa.json no lo trae)."})
        # rótulo: la primera vez que se nombra a un personaje que importa
        for p in personajes:
            nombre, clave = p["nombre"], _plano(p["nombre"])
            m = re.search(rf"\b{re.escape(clave)}\b", _plano(texto))
            if clave in presentados or not m:
                continue
            presentados.add(clave)
            if menciones.get(nombre, 0) < 2:
                descartes.append({"tipo": "rotulo", "texto": nombre, "frase_id": f["id"],
                                  "motivo": "Se nombra una sola vez: no hace falta presentarlo."})
                continue
            suyos = [h for h in hechos if any(_plano(x) == clave for x in h.get("personajes", []))]
            primero = min(suyos, key=lambda h: h["inicio"]) if suyos else None
            if primero and primero.get("importancia", 0) >= 5 and dur_p and primero["inicio"] >= dur_p * 0.75:
                descartes.append({"tipo": "rotulo", "texto": nombre, "frase_id": f["id"],
                                  "motivo": "Aparece recién en un momento clave del final: presentarlo adelantaría "
                                            "la revelación."})
                continue
            aspecto = _raices(p.get("aspecto", "")) - {"perso", "hombr", "mujer"}
            tramos = [tuple(x) for x in (f.get("fuentes") or [f["fuente"]])]
            se_ve = [t["n"] for t in tomas if any(t["inicio"] < b and t["fin"] > a for a, b in tramos)
                     and aspecto & _raices(por_n.get(t["n"], {}).get("descripcion", ""))]
            motivo = f"Primera vez que la narración nombra a {nombre}: el rótulo ayuda a ubicarlo."
            if p.get("papel"):
                motivo += " Solo el nombre, sin su papel, para no adelantar nada."
            if not se_ve:
                motivo += " No se comprobó que se le vea en ese momento."
            if not poner(f, "rotulo", nombre, _voz_en(texto, m.start(), dur, f.get("tiempos")), motivo,
                         {"nombre_en_la_voz": nombre, "tomas_con_su_aspecto": se_ve[:3]}, "alta" if se_ve else "media",
                         descartar=False):
                presentados.discard(clave)  # no hubo hueco: se presenta la próxima vez que se le nombre
        # salto de tiempo
        s = _salto(texto)
        if s and not f.get("tarjeta"):
            if not s[2] and reloj - ultimo_chico < CHICO_CADA_S:
                descartes.append({"tipo": "tarjeta_tiempo", "texto": s[1], "frase_id": f["id"],
                                  "motivo": "Salto corto muy seguido de otro: tantas tarjetas cansan."})
            elif poner(f, "tarjeta_tiempo", s[1], _voz_en(texto, s[0], dur, f.get("tiempos")),
                       "La narración salta en el tiempo: la tarjeta lo deja claro sin cortar la historia.",
                       {"frase": texto[:120]}, "alta" if s[2] else "media") and not s[2]:
                ultimo_chico = reloj
        # cambio de lugar
        lg = _lugar(texto, nombres)
        if lg and not f.get("lugar"):
            poner(f, "tarjeta_lugar", lg[1], _voz_en(texto, lg[0], dur, f.get("tiempos")),
                  f"La historia se muda a {lg[1].lower()}: la tarjeta ubica al espectador.", {"frase": texto[:120]},
                  lg[2])
        reloj += dur
    resumen = {k: sum(1 for t in tarjetas if t["tipo"] == k) for k in DURACION}
    resumen["para_revisar"] = sum(1 for t in tarjetas if t["estado"] == "revisar")
    return {"version": VERSION, "tarjetas": tarjetas, "descartes": descartes, "resumen": resumen}


# ---------------------------------------------------------------- formato del panel de acabado (PR #14)
TIPO_PANEL = {"titulo": "titulo", "rotulo": "personaje", "tarjeta_tiempo": "tiempo", "tarjeta_lugar": "lugar"}


def a_graficos(datos: dict, huella_guion: str) -> dict:
    """Las tarjetas en el formato que lee el panel de acabado (entender/graficos-propuestos.json,
    docs/24-acabado-grafico.md). El panel hoy solo tiene «arriba» y «abajo»: el rótulo va abajo y las tarjetas
    centradas, arriba, hasta que haya «centro». Lo que quedó para revisar va como «omitir», con su motivo."""
    graficos = []
    for t in datos["tarjetas"]:
        motivo = t["motivo"] + (" " + t["aviso"] if t.get("aviso") else "")
        graficos.append({"id": t["id"], "frase_id": t["frase_id"], "tipo": TIPO_PANEL[t["tipo"]], "texto": t["texto"],
                         "inicio": t["entra_s"], "fin": round(t["entra_s"] + t["dura_s"], 2),
                         "posicion": "abajo" if t["tipo"] == "rotulo" else "arriba",
                         "estado": "omitir" if t["estado"] == "revisar" else "por_confirmar", "motivo": motivo[:500]})
    return {"version": 1, "huella_guion": huella_guion, "graficos": graficos}


# ---------------------------------------------------------------- proyecto
def para_proyecto(carpeta: Path) -> dict:
    """Arma y guarda tarjetas.json (informe completo) y entender/graficos-propuestos.json (lo que lee el panel)."""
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
                       "gancho": bool(crudo.get(f.id, {}).get("gancho")), "gesto": f.gesto, "dur_voz": dur,
                       "rotulo": f.rotulo, "lugar": f.lugar, "tarjeta": f.tarjeta})
    datos = proponer(frases, leer(ent / "mapa.json"), (leer(ent / "tomas.json") or {}).get("tomas", []),
                     leer(ent / "imagen.json") or [], leer(carpeta / "momentos_clave.json"))
    guardar_json(carpeta / "tarjetas.json", datos)
    from ..archivos import huella
    guardar_json(ent / "graficos-propuestos.json", a_graficos(datos, huella(carpeta / "guion.json")))
    return datos
