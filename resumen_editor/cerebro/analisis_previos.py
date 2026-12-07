"""Importar análisis de referencia hechos antes (carpetas «video N» con ficha.json y transcripcion.json).

Jhon tiene en su PC los análisis de los 8 resúmenes que se estudiaron antes de crear la app (C:\\cnt\\analisis).
Las medidas ya vienen dentro del instalador (`conocimiento.fichas_base`), pero la narración real de cada
video no: es texto de otros canales y no se publica en el repositorio. Este módulo la lee **en su PC** y la
guarda en la memoria local, para que el guionista tenga ejemplos reales de cómo narran:

- el gancho (lo que se dice en los primeros segundos), como fila «gancho»;
- la narración en ventanas de ~30 s, como filas «narracion_real» (el guionista las busca por parecido);
- las observaciones (observaciones.md), como filas «nota».

Cada carpeta se reconoce como uno de los videos de fábrica por su duración; si no coincide con ninguno,
se guarda como un video previo más. Volver a importar la misma carpeta reemplaza lo anterior, no duplica.
Nada de esto depende de una película concreta.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

from . import conocimiento

PREFIJO = "previo:"
GANCHO_S = 45.0        # lo que se dice antes de esto cuenta como gancho
VENTANA_S = 30.0       # tamaño de cada ejemplo de narración
TOLERANCIA_S = 3.0     # diferencia de duración aceptada para reconocer un video de fábrica


def _leer_json(ruta: Path):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def carpetas(raiz: Path) -> list[Path]:
    """Las subcarpetas que parecen un análisis (tienen transcripcion.json), en orden natural."""
    raiz = Path(raiz)
    if not raiz.is_dir():
        raise FileNotFoundError(f"No se encuentra la carpeta: {raiz}")

    def orden(p: Path):
        return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.name.lower())]
    return sorted((p for p in raiz.iterdir() if p.is_dir() and (p / "transcripcion.json").is_file()), key=orden)


def _segmentos(t) -> list[dict]:
    lista = t if isinstance(t, list) else (t or {}).get("segmentos") or (t or {}).get("segments") or []
    salida = []
    for s in lista:
        try:
            texto = str(s["texto"] if "texto" in s else s["text"]).strip()
            ini, fin = float(s.get("inicio", s.get("start"))), float(s.get("fin", s.get("end")))
        except (KeyError, TypeError, ValueError):
            continue
        if texto and fin > ini:
            salida.append({"inicio": ini, "fin": fin, "texto": re.sub(r"\s+", " ", texto)})
    return sorted(salida, key=lambda s: s["inicio"])


def reconocer(duracion: float | None, base: list[dict] | None = None) -> dict | None:
    """El video de fábrica con esa duración (± TOLERANCIA_S), o None."""
    if not duracion:
        return None
    base = conocimiento.fichas_base() if base is None else base
    cerca = [f for f in base if abs(float(f.get("duracion") or 0) - float(duracion)) <= TOLERANCIA_S]
    return min(cerca, key=lambda f: abs(float(f["duracion"]) - float(duracion))) if cerca else None


def leer(carpeta: Path, base: list[dict] | None = None) -> dict:
    """Lo que se puede sacar de una carpeta de análisis, sin tocar la memoria."""
    carpeta = Path(carpeta)
    segs = _segmentos(_leer_json(carpeta / "transcripcion.json"))
    ficha = _leer_json(carpeta / "ficha.json") or {}
    info = _leer_json(carpeta / "info.json") or {}
    duracion = ficha.get("duracion_s") or info.get("duracion_s") or (segs[-1]["fin"] if segs else None)
    fabrica = reconocer(duracion, base)
    ident = fabrica["video"] if fabrica else re.sub(r"[^a-z0-9]+", "-", carpeta.name.lower()).strip("-")
    nombre = carpeta.name
    clave = hashlib.sha256(os.path.normcase(str(carpeta.resolve())).encode()).hexdigest()[:32]

    gancho = " ".join(s["texto"] for s in segs if s["inicio"] < GANCHO_S).strip()
    ventanas, actual = [], None
    for s in segs:
        if s["inicio"] < GANCHO_S:
            continue
        if actual is None or s["fin"] - actual["inicio"] > VENTANA_S:
            actual = {"inicio": s["inicio"], "fin": s["fin"], "texto": s["texto"]}
            ventanas.append(actual)
        else:
            actual["fin"], actual["texto"] = s["fin"], actual["texto"] + " " + s["texto"]
    notas = []
    obs = carpeta / "observaciones.md"
    if obs.is_file():
        for linea in obs.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea.startswith(("#", "|")):
                continue
            linea = re.sub(r"[*`]", "", linea.lstrip("-0123456789. ")).strip()
            if len(linea) >= 25:
                notas.append(linea[:600])
    return {"id": ident, "clave_memoria": clave, "nombre": nombre, "carpeta": carpeta.name, "de_fabrica": bool(fabrica),
            "duracion": duracion, "gancho": gancho, "ventanas": ventanas, "notas": notas}


def filas(a: dict) -> list[dict]:
    """Las filas para la memoria (mismo formato que `memoria.guardar_filas`)."""
    vid = PREFIJO + a["clave_memoria"]
    salida = []
    if a["gancho"]:
        salida.append({"video": vid, "inicio": 0.0, "funcion": "gancho", "recurso": "gancho real",
                       "frase": a["gancho"][:1200], "por_que": f"así empieza {a['nombre']}", "tono": ""})
    for v in a["ventanas"]:
        minuto = f"{int(v['inicio'] // 60)}:{int(v['inicio'] % 60):02d}"
        salida.append({"video": vid, "inicio": round(v["inicio"], 2), "funcion": "narracion_real",
                       "recurso": "narración", "frase": v["texto"][:1200],
                       "por_que": f"narración real de {a['nombre']} ({minuto})", "tono": ""})
    for n in a["notas"]:
        salida.append({"video": vid, "inicio": 0.0, "funcion": "nota", "recurso": "observación",
                       "frase": n, "por_que": f"observado en {a['nombre']}", "tono": ""})
    return salida


def importar(raiz: Path, aviso=None) -> dict:
    """Lee todas las carpetas de análisis de `raiz` y las guarda en la memoria local. Necesita Ollama
    (para los vectores de la memoria). Devuelve qué se importó de cada carpeta."""
    from . import memoria
    aviso = aviso or (lambda *a, **k: None)
    hechas, base = [], conocimiento.fichas_base()
    lista = carpetas(raiz)
    if not lista:
        raise ValueError("En esa carpeta no hay análisis (subcarpetas con transcripcion.json).")
    for i, c in enumerate(lista):
        aviso(f"Leyendo {c.name}", 100 * i / len(lista))
        a = leer(c, base)
        n = memoria.guardar_filas(filas(a), reemplazar_video=PREFIJO + a["clave_memoria"],
                                  revisar=lambda: aviso(f"Guardando {c.name}", 100 * i / len(lista)))
        hechas.append({"carpeta": c.name, "video": a["clave_memoria"], "nombre": a["nombre"], "de_fabrica": a["de_fabrica"],
                       "filas": n, "ventanas": len(a["ventanas"]), "con_gancho": bool(a["gancho"])})
    aviso("Análisis importados", 100)
    return {"carpeta": str(raiz), "videos": hechas, "filas": sum(h["filas"] for h in hechas)}
