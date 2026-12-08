"""Capa 5 · Narración: cómo cuenta el canal la historia.

El modelo de texto lee la narración por ventanas de ~90 s, junto con lo que se ve en pantalla en
ese momento, y marca cada recurso: gancho, chiste, apodo, exageración, groserías, eufemismos,
pausas dramáticas, cambios de tono, cierre. De cada recurso queda la frase exacta y por qué funciona,
para que la memoria pueda dar ejemplos reales al escribir guiones nuevos.

Además se mide (sin IA) si los cortes de imagen caen en las pausas de la voz.
"""
from __future__ import annotations

import json
import re
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field

from . import ia

VENTANA_S = 90.0


class Funcion(str, Enum):
    gancho = "gancho"
    presentacion = "presentacion"
    trama = "trama"
    chiste = "chiste"
    reaccion = "reaccion"
    tension = "tension"
    transicion = "transicion"
    cierre = "cierre"
    autopromocion = "autopromocion"


class Recurso(str, Enum):
    apodo = "apodo"
    exageracion = "exageracion"
    comparacion = "comparacion"
    pregunta = "pregunta_al_espectador"
    ironia = "ironia"
    groseria = "groseria"
    eufemismo = "eufemismo"
    referencia = "referencia_cultural"
    anticipacion = "anticipacion"
    juicio = "juicio_moral"
    ninguno = "ninguno"


class Momento(BaseModel):
    inicio: float
    fin: float
    funcion: Funcion
    recurso: Recurso
    frase: str = Field(description="la frase exacta del narrador, copiada tal cual")
    por_que_funciona: str = Field(description="en una frase: qué efecto busca en el espectador")


class Ventana(BaseModel):
    momentos: list[Momento]
    tono: str = Field(description="tono general de la narración en esta ventana, en pocas palabras")
    apodos: list[str] = Field(description="apodos que el narrador pone a personajes, tal como los dice")


class Gancho(BaseModel):
    tipo: str = Field(description="cómo engancha: pregunta, promesa, adelanto del final, chiste, dato curioso…")
    promesa: str = Field(description="qué le promete al espectador si se queda")
    frase: str = Field(description="la frase del gancho copiada tal cual")
    segundos_hasta_la_historia: float = Field(description="segundo en que empieza a contarse la película")


SISTEMA = ("Eres un guionista experto en resúmenes de películas para YouTube en español latino. Analizas la "
           "narración de otros canales para aprender su oficio: cómo enganchan, cómo meten humor y cómo mantienen "
           "la atención. Copias las frases exactas, nunca las inventas.")

PEDIDO = """Narración de un resumen de película entre los segundos {a:.0f} y {b:.0f} de un video de {dur:.0f} s.
{donde}
Cada línea: [inicio-fin] texto. Entre corchetes dobles, lo que se ve en pantalla.

{lineas}

Marca los momentos donde el narrador usa un recurso (chiste, apodo, exageración, groseria, eufemismo,
pregunta al espectador, ironía, anticipación, juicio moral…) o cambia de función. Funciones:
- gancho: SOLO antes de que empiece la historia (antes del segundo {historia:.0f}).
- cierre: SOLO el final del video («eso fue…», la pregunta al público, la secuela), no el final de una escena.
- tension: una complicación nueva, casi siempre detrás de un «pero».
- reaccion o chiste: comentario corto del narrador en primera persona que no avanza la historia.
- transicion: salto de tiempo o de lugar («al día siguiente», «mientras tanto»).
Un apodo es un nombre INVENTADO por el narrador para burlarse («el lindo», «Amy Lardilla»); los nombres
de los personajes y el nombre del canal no son apodos.
Si una frase no tiene sentido, es un error de transcripción: no le inventes un recurso.
No marques las frases que solo cuentan la trama sin ningún recurso."""

PEDIDO_GANCHO = """Primeros segundos de un resumen de película:

{lineas}

Describe el gancho: cómo intenta que el espectador no se vaya."""


def _lineas(tramos: list[dict], vistas: dict[int, dict], tomas: list[dict], a: float, b: float) -> str:
    salida = []
    for t in tramos:
        if t["fin"] <= a or t["inicio"] >= b or t["hablante"] != "narrador":
            continue
        se_ve = [vistas[x["n"]]["descripcion"] for x in tomas
                 if x["n"] in vistas and x["inicio"] < t["fin"] and x["fin"] > t["inicio"]]
        vista = f"  [[{' / '.join(dict.fromkeys(se_ve))[:240]}]]" if se_ve else ""
        salida.append(f"[{t['inicio']:.1f}-{t['fin']:.1f}] {t['texto']}{vista}")
    return "\n".join(salida)


INICIO_HISTORIA = re.compile(r"\b(la (pel[ií]cula|historia) (empieza|comienza|arranca)|todo (va a )?(empieza|empezar|"
                             r"comienza|comenzar)|empezamos|comenzamos)\b", re.IGNORECASE)
GENERICOS = {"el chico", "la chica", "el protagonista", "la protagonista", "nuestro protagonista",
             "nuestra protagonista", "el hombre", "la mujer", "el tipo", "la niña", "el niño"}
CIERRE_ULTIMOS_S = 60.0


def inicio_historia(tramos: list[dict], dato_ia: float | None = None, hasta: float = 120.0) -> float | None:
    """Segundo en que el narrador arranca la película («la película empieza con…»). Si no lo dice, el dato de la IA."""
    for t in tramos:
        if t["inicio"] > hasta:
            break
        if t.get("hablante", "narrador") == "narrador" and INICIO_HISTORIA.search(t["texto"]):
            m = INICIO_HISTORIA.search(t["texto"])
            palabras_antes = len(t["texto"][:m.start()].split())
            dur = max(0.1, t["fin"] - t["inicio"])
            total = max(1, len(t["texto"].split()))
            return round(t["inicio"] + dur * palabras_antes / total, 1)
    return dato_ia


def apodos_validos(apodos: list[str], tramos: list[dict]) -> list[str]:
    """Quita nombres de personajes, el nombre del canal y palabras genéricas que la IA toma por apodos."""
    salida = []
    for a in apodos:
        x = re.sub(r"\s*\(.*?\)\s*", " ", a).strip(" «»\"'.").strip()  # sin explicaciones entre paréntesis
        bajo = x.casefold()
        if not x or bajo in GENERICOS or any(p in bajo for p in ("resumen", "canal", "suscrib")):
            continue
        palabras = x.split()
        if all(w[:1].isupper() for w in palabras):  # nombres propios (Bee, Scott Delacorte) no son apodos
            continue
        if re.fullmatch(r"(el|la) (señor|señora|señorita|doctor|doctora|profesor|profesora)( [A-ZÁÉÍÓÚÑ]\w*)+", x):
            continue  # «el señor Halabi» es su nombre con un título
        salida.append(x)
    return sorted(set(salida))


def ordenar_funciones(momentos: list[dict], historia: float | None, dur: float) -> list[dict]:
    """El gancho solo existe antes de que empiece la historia y el cierre solo al final del video.
    Lo que la IA marcó fuera de su lugar pasa a tensión o transición."""
    salida = []
    for m in momentos:
        m = dict(m)
        if m["funcion"] == "gancho" and historia is not None and m["inicio"] >= historia:
            m["funcion"] = "tension" if m.get("recurso") not in ("ninguno", None) else "trama"
            m["corregido"] = "gancho fuera del inicio"
        elif m["funcion"] == "cierre" and m["inicio"] < dur - CIERRE_ULTIMOS_S:
            m["funcion"] = "transicion"
            m["corregido"] = "cierre a mitad del video"
        salida.append(m)
    return salida


def corregir(previo: dict, tramos: list[dict], dur: float) -> dict:
    """Aplica las correcciones de arriba a un análisis (nuevo o ya guardado) y rehace el resumen."""
    gancho = previo.get("gancho") or {}
    historia = inicio_historia(tramos, gancho.get("segundos_hasta_la_historia"))
    if historia is not None:
        gancho["segundos_hasta_la_historia"] = historia
        previo["gancho"] = gancho
    for v in previo.get("ventanas", []):
        v["momentos"] = ordenar_funciones(v.get("momentos", []), historia, dur)
        v["apodos"] = apodos_validos(v.get("apodos", []), tramos)
    return previo


def _resumen(previo: dict, tomas: list[dict], audio: dict, palabras: dict, dur: float) -> dict:
    ventanas = previo["ventanas"]
    momentos = [m for v in ventanas for m in v["momentos"]]
    cuenta: dict[str, int] = {}
    for m in momentos:
        cuenta[m["recurso"]] = cuenta.get(m["recurso"], 0) + 1
    minutos = max(dur / 60, 1e-6)
    return {
        "recursos_por_minuto": {k: round(v / minutos, 2) for k, v in sorted(cuenta.items(), key=lambda x: -x[1])},
        "chistes_por_minuto": round(sum(1 for m in momentos if m["funcion"] in ("chiste", "reaccion")) / minutos, 2),
        "apodos": sorted({x for v in ventanas for x in v["apodos"]}),
        "cortes_en_pausas": cortes_en_pausas(tomas, audio.get("pausas", {}).get("lista", [])),
        "palabras_por_minuto": palabras.get("palabras_por_minuto"),
    }


def cortes_en_pausas(tomas: list[dict], pausas: list[list[float]], tolerancia: float = 0.25) -> float:
    """Qué parte de los cortes cae en una pausa de la voz (o muy cerca)."""
    if len(tomas) < 2:
        return 0.0
    dentro = 0
    for t in tomas[1:]:
        c = t["inicio"]
        if any(p[0] - tolerancia <= c <= p[1] + tolerancia for p in pausas):
            dentro += 1
    return round(dentro / (len(tomas) - 1), 2)


def analizar(carpeta: Path, palabras: dict, tomas: list[dict], vistas: list[dict], audio: dict,
             dur: float, aviso=None) -> dict:
    destino = carpeta / "narracion.json"
    previo = json.loads(destino.read_text(encoding="utf-8")) if destino.exists() else {"ventanas": []}
    if previo.get("completo"):
        if not previo.get("corregido"):  # análisis guardado con la versión anterior: se corrige sin repetir la IA
            corregir(previo, palabras["tramos"], dur)
            previo["resumen"] = _resumen(previo, tomas, audio, palabras, dur)
            previo["corregido"] = True
            destino.write_text(json.dumps(previo, ensure_ascii=False, indent=1), encoding="utf-8")
        return previo
    por_n = {v["n"]: v for v in vistas}
    tramos = palabras["tramos"]
    if "gancho" not in previo:
        lineas = _lineas(tramos, por_n, tomas, 0, 60)
        try:
            previo["gancho"] = json.loads(ia.estructurado(PEDIDO_GANCHO.format(lineas=lineas), Gancho,
                                                          papel="rapido", sistema=SISTEMA).model_dump_json())
        except ia.ErrorIA:
            previo["gancho"] = dict(ia.vacio(Gancho), sin_respuesta=True)
    ventanas = previo["ventanas"]
    historia = inicio_historia(tramos, previo["gancho"].get("segundos_hasta_la_historia")) or 30.0
    a = len(ventanas) * VENTANA_S
    while a < dur:
        b = min(dur, a + VENTANA_S)
        lineas = _lineas(tramos, por_n, tomas, a, b)
        if a < historia:
            donde = f"Aquí está el gancho: la historia empieza en el segundo {historia:.0f}."
        elif b >= dur - CIERRE_ULTIMOS_S:
            donde = "Este es el final del video: aquí puede estar el cierre."
        else:
            donde = "Esta parte es la mitad de la historia: aquí no hay gancho ni cierre."
        if lineas:
            try:
                r = ia.estructurado(PEDIDO.format(a=a, b=b, dur=dur, donde=donde, historia=historia, lineas=lineas),
                                    Ventana, papel="rapido", sistema=SISTEMA, contexto=8192)
                ventanas.append({"desde": a, "hasta": b, **json.loads(r.model_dump_json())})
            except ia.ErrorIA:  # un trozo que el modelo no pudo leer no tumba todo el estudio
                ventanas.append({"desde": a, "hasta": b, **ia.vacio(Ventana), "sin_respuesta": True})
        else:
            ventanas.append({"desde": a, "hasta": b, "momentos": [], "tono": "", "apodos": []})
        destino.write_text(json.dumps(previo, ensure_ascii=False, indent=1), encoding="utf-8")
        if aviso:
            aviso("Estudiando la narración", 100 * b / dur)
        a = b
    ia.liberar("rapido")
    corregir(previo, tramos, dur)
    previo["resumen"] = _resumen(previo, tomas, audio, palabras, dur)
    previo["corregido"] = True
    previo["completo"] = True
    destino.write_text(json.dumps(previo, ensure_ascii=False, indent=1), encoding="utf-8")
    return previo
