"""Hallazgos de un resumen de referencia que el usuario puede incorporar al manual.

Las propuestas aprobadas («usar») son lo ÚNICO que un video de la cola le enseña al manual, así que cada una
tiene que decir algo concreto de ESE canal, con su medida y su ejemplo real. Antes eran frases fijas («usar
una pausa o un cambio de energía…») iguales en todos los videos, y con mascotas que eran el logo del canal.

Las técnicas salen de lo que se puede medir y de las palabras exactas del narrador (transcripción), no de
las explicaciones de la IA, que en los videos 4.4 y 8.8 resultaron poco fiables.
"""
from __future__ import annotations

import json
import re

from ..archivos import guardar_json

FOCOS = {"todo", "gancho", "ritmo", "avatar", "narracion"}
GRUPO = {"gancho": "gancho", "ritmo": "ritmo", "avatar": "avatar", "narracion": "narracion",
         "reacciones": "narracion", "cierre": "narracion"}

TITULO = re.compile(r"\b(por eso hoy|hoy (vamos|les traigo|veremos|te traigo)|sumergirnos|bienvenidos? a|"
                    r"en [\w ]{2,25}res[uú]men(es)?)\b", re.I)
PERO = re.compile(r"\bpero\b", re.I)
SALTO = re.compile(r"\b(al d[ií]a siguiente|m[aá]s tarde|mientras tanto|horas despu[eé]s|d[ií]as despu[eé]s|"
                   r"a la ma[ñn]ana siguiente|esa (misma )?noche|tiempo despu[eé]s)\b", re.I)
REACCION = re.compile(r"(¿en serio|no me digas|ah[ií] voy|¿cu[aá]ntos|qu[eé] (asco|miedo|vaina|loco)|¡[^!]{1,30}!|"
                      r"\byo (tambi[eé]n|que|no)\b|\bme (imagino|pregunto)\b)", re.I)
# formas con las que cierran los canales; en el 5.5: «Esto fue The Late Bloomer. no olviden darle like, comentar…»
CIERRE = re.compile(r"\b(es[ot]o fue|coment(a|ar|en|ame|alo|enlo|arios)|d[eé]jame en los comentarios|qu[eé] pel[ií]cula|"
                    r"otras pel[ií]culas|suscr[ií](bete|birse|banse|base)|(dale|darle|den) (un )?like|campanita|"
                    r"segunda parte|secuela|nos vemos)\b", re.I)
# final en suspenso, sin pedir nada; en el 6.6: «Lo que Tessa todavía no sabe es que Harding le está ocultando
# algo… Y ese secreto terminará cambiándolo absolutamente todo.»
INTRIGA = re.compile(r"\b((todav[ií]a|a[uú]n) no sabe|desconoce|secreto|oculta(ndo)?|cambi[aá]r?(lo|la)? "
                     r"(absolutamente )?todo|cambi[aá]ndolo (absolutamente )?todo)\b", re.I)
CIERRE_S = 60.0


def _texto(tramos: list[dict], a: float, b: float) -> list[dict]:
    return [t for t in tramos if t.get("hablante", "narrador") == "narrador" and t["inicio"] < b and t["fin"] > a]


def _frases(tramos: list[dict]) -> list[tuple[float, str]]:
    salida = []
    for t in tramos:
        partes = re.split(r"(?<=[.!?¿¡…])\s+", t["texto"])
        paso = (t["fin"] - t["inicio"]) / max(1, len(partes))
        salida += [(t["inicio"] + i * paso, p.strip()) for i, p in enumerate(partes) if p.strip()]
    return salida


def _cortes_por_minuto(tomas: list[dict], a: float, b: float) -> float | None:
    if b - a < 5:
        return None
    n = sum(1 for t in tomas[1:] if a <= t["inicio"] < b)
    return round(n / ((b - a) / 60), 1)


def proponer(carpeta, foco, tomas, vistas, narracion, duracion):
    propuestas = []

    def agregar(tipo, inicio, fin, evidencia, tecnica, medida=None):
        if foco == "todo" or foco == GRUPO.get(tipo, tipo):
            propuestas.append({"id": len(propuestas) + 1, "tipo": tipo, "inicio": round(inicio, 1),
                               "fin": round(fin, 1), "evidencia": evidencia, "tecnica": tecnica,
                               **({"medida": medida} if medida else {}), "estado": "pendiente"})

    pal_ruta = carpeta / "palabras.json"
    tramos = json.loads(pal_ruta.read_text(encoding="utf-8"))["tramos"] if pal_ruta.exists() else []
    frases = _frases(_texto(tramos, 0, duracion))
    minutos = max(duracion / 60, 1e-6)
    gancho = narracion.get("gancho") or {}
    historia = gancho.get("segundos_hasta_la_historia")

    # --- gancho: duración, primera frase real, anuncio del título y ritmo de cortes ---
    if isinstance(historia, (int, float)) and 3 <= historia <= 120:
        del_gancho = [f for t0, f in frases if t0 < historia]
        primera = del_gancho[0] if del_gancho else gancho.get("frase", "")
        titulo = next((f for f in del_gancho if TITULO.search(f)), "")
        c_gancho, c_resto = _cortes_por_minuto(tomas, 0, historia), _cortes_por_minuto(tomas, historia, duracion)
        giro = next((f for f in del_gancho[1:] if PERO.match(f.strip())), "")
        if titulo or not giro:
            partes = [f"Gancho de {historia:.0f} s: abre con la premisa y el conflicto en una frase"]
        else:  # como el 6.6: presenta a la protagonista y luego gira con «Pero las cosas están a punto de cambiar…»
            partes = [f"Gancho de {historia:.0f} s: presenta al protagonista en pocas frases y gira hacia el conflicto "
                      f"con un «pero» («{' '.join(giro.split()[:8])}…»)"]
        if titulo:
            partes.append("y anuncia el título antes de contar la película")
        if c_gancho and c_resto and c_gancho > c_resto * 1.15:
            partes.append(f"cortando más rápido que el resto ({c_gancho:.0f} contra {c_resto:.0f} cortes por minuto)")
        agregar("gancho", 0.0, historia, primera + (f" … {titulo}" if titulo and titulo != primera else ""),
                ", ".join(partes) + ".", {"segundos": round(historia, 1), "cortes_gancho": c_gancho,
                                          "cortes_resto": c_resto})

    # --- narración: velocidad, «pero», saltos de tiempo ---
    resumen = narracion.get("resumen") or {}
    ppm = resumen.get("palabras_por_minuto")
    peros = [(t0, f) for t0, f in frases if PERO.search(f)]
    if ppm:
        agregar("narracion", 0.0, duracion, f"{ppm:.0f} palabras por minuto; «pero» {len(peros) / minutos:.1f} veces por minuto"
                + (f" (ej.: «{peros[len(peros) // 2][1][:120]}»)" if peros else ""),
                f"Narrar a unas {ppm:.0f} palabras por minuto, casi sin silencios, y meter un «pero» que complique la "
                f"historia cada {60 / max(len(peros) / minutos, 0.1):.0f} s más o menos.",
                {"palabras_por_minuto": ppm, "pero_por_minuto": round(len(peros) / minutos, 2)})
    saltos = [(t0, f) for t0, f in frases if SALTO.search(f)]
    if len(saltos) >= 2:
        t0, f = saltos[0]
        agregar("narracion", t0, t0 + 4, f"{len(saltos)} saltos de tiempo dichos en voz alta; ej.: «{f[:120]}»",
                "Decir los saltos de tiempo en voz alta («al día siguiente», «más tarde», «mientras tanto») para que "
                "el público no se pierda cuando cambia la escena.", {"saltos": len(saltos)})

    # --- reacciones del narrador en primera persona ---
    reacciones = [(t0, f) for t0, f in frases if REACCION.search(f) and len(f.split()) <= 14]
    if len(reacciones) >= 2:
        ejemplos = " · ".join(f"«{f[:70]}»" for _, f in reacciones[:3])
        agregar("reacciones", reacciones[0][0], reacciones[0][0] + 3,
                f"{len(reacciones)} reacciones cortas ({len(reacciones) / minutos:.1f} por minuto): {ejemplos}",
                f"Meter una reacción corta del narrador (2 o 3 s, en primera persona) unas {len(reacciones) / minutos:.1f} "
                "veces por minuto, sin parar la historia; el mapache las dice con su acento y sin groserías crudas.",
                {"reacciones_por_minuto": round(len(reacciones) / minutos, 2)})

    # --- cierre: lo que dice de verdad en el último minuto ---
    final = [(t0, f) for t0, f in frases if t0 >= duracion - CIERRE_S and (CIERRE.search(f) or INTRIGA.search(f))]
    if final:
        t0, f = final[0]
        dicho = " ".join(x for _, x in final).lower()
        pasos = []
        if re.search(r"es[ot]o fue", dicho):
            pasos.append("repetir el título («Esto fue …»)")
        if re.search(r"segunda parte|secuela", dicho) or INTRIGA.search(dicho):
            pasos.append("dejar una intriga abierta (un secreto que el protagonista no sabe y que lo cambiará "
                         "todo) para que quieran la segunda parte")
        pedidos = [n for n, r in (("like", r"like"), ("comentar qué película quieren ver", r"coment|otras pel"),
                                  ("suscribirse", r"suscr"), ("activar la campanita", r"campanita")) if re.search(r, dicho)]
        if pedidos:
            pasos.append("pedir " + ", ".join(pedidos))
        agregar("cierre", t0, duracion, " … ".join(f"«{x[:100]}»" for _, x in final[:3]),
                "Cerrar en los últimos segundos: " + "; luego ".join(pasos or ["despedirse"]) + ", en una o dos frases "
                "y sin alargar el final.")

    # --- avatar: solo si de verdad se vio varias veces y no es el logo ---
    # si la visión confundió el logo con el personaje en este video, sus «avatares» tampoco son de fiar
    vision_confiable = not any(v.get("corregido") for v in vistas)
    del_canal = [v for v in vistas if v.get("tipo") == "personaje_del_canal" and not v.get("corregido")]
    por_n = {t["n"]: t for t in tomas}
    if vision_confiable and len(del_canal) >= 3:
        primeras = [por_n[v["n"]] for v in del_canal if v["n"] in por_n]
        if primeras:
            durs = sorted(t["fin"] - t["inicio"] for t in primeras)
            agregar("avatar", primeras[0]["inicio"], primeras[0]["fin"],
                    f"{len(del_canal)} tomas con el personaje del canal; ej.: {del_canal[0].get('descripcion', '')[:120]}",
                    f"Usar planos propios del personaje unas {len(del_canal) / minutos:.1f} veces por minuto, de unos "
                    f"{durs[len(durs) // 2]:.1f} s, para reacciones fuertes; luego volver a la película.",
                    {"apariciones": len(del_canal)})
    pegados: dict[tuple[str, str], list[int]] = {}
    for v in vistas:
        for s in v.get("superpuesto", []):
            q = s["que"].strip().lower()
            if q.startswith("marca de agua") or not re.search("avatar|mascota|personaje", q):
                continue
            pegados.setdefault((q, s["lugar"]), []).append(v["n"])
    figura = max(pegados.items(), key=lambda x: len(x[1]), default=None)
    if vision_confiable and figura and len(figura[1]) >= 3 and figura[1][0] in por_n:
        (q, lugar), ns = figura
        t = por_n[ns[0]]
        agregar("avatar", t["inicio"], t["fin"], f"{q} en {lugar.replace('_', ' ')}, visto {len(ns)} veces",
                f"Poner la reacción del personaje en la esquina {lugar.replace('_', ' ')} (sin tapar caras ni "
                "subtítulos) y quitarla en 2 o 3 s.", {"apariciones": len(ns)})

    # --- ritmo de cortes ---
    if len(tomas) >= 2:
        largo = sorted(t["fin"] - t["inicio"] for t in tomas)
        mediana = largo[len(largo) // 2]
        p90 = largo[int(len(largo) * 0.9)]
        ejemplo = min(tomas, key=lambda t: abs(t["fin"] - t["inicio"] - mediana))
        agregar("ritmo", ejemplo["inicio"], ejemplo["fin"],
                f"Toma típica de {mediana:.2f} s; 9 de cada 10 duran menos de {p90:.1f} s; "
                f"{len(tomas) / minutos:.0f} cortes por minuto.",
                f"Cortar cada {mediana:.1f} s más o menos y dejar tomas de más de {p90:.1f} s solo con motivo (un "
                "remate, una reacción, una escena triste).",
                {"mediana_s": round(mediana, 2), "p90_s": round(p90, 2),
                 "cortes_por_minuto": round(len(tomas) / minutos, 1)})
    guardar_json(carpeta / "propuestas.json", propuestas)
    return propuestas
