"""Fase 2 · Reglas de edición que se ganan su lugar película por película.

Una regla dice qué hacer en un tipo de escena («cuando un personaje nombra un objeto, la imagen muestra
el objeto en esa palabra»). Nace **a prueba** y solo pasa a **activa** cuando la confirman varias
películas distintas. Si falla seguido, se **retira**. Jhon puede aprobarla o rechazarla, y también dejar
una preferencia solo para una película.

Se cuenta **una vez por película**: repetir la misma escena diez veces en una película no vale como diez
pruebas. Así una costumbre de una sola película (o de un solo canal) no se vuelve regla general.

Las reglas viven en `memoria/reglas.json`, junto a la memoria de ejemplos (LanceDB).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata
from pathlib import Path

ARCHIVO = Path(os.environ.get("RESUMEN_EDITOR_DATOS", Path.home() / "Documents" / "Resumen Editor")) / "memoria" / "reglas.json"

MIN_PELICULAS = 3        # películas distintas que deben confirmarla para activarse
MAX_FALLO = 1 / 3        # proporción de películas con fallo que tolera una regla activa
MIN_FALLOS_RETIRO = 3    # películas con fallo a partir de las que se puede retirar

TIPOS = ("accion_con_objeto", "dialogo_reaccion", "accion_muda", "susto", "salto_tiempo", "revelacion",
         "cancion_o_sonido", "romance", "despedida", "humor", "presentacion_personaje", "gancho", "cierre", "general")

_cerrojo = threading.Lock()


def _ahora() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:80]


def _leer() -> list[dict]:
    if ARCHIVO.exists():
        return json.loads(ARCHIVO.read_text(encoding="utf-8"))
    return []


def _guardar(reglas: list[dict]) -> None:
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARCHIVO.with_suffix(".tmp")
    tmp.write_text(json.dumps(reglas, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ARCHIVO)


def estado(r: dict) -> str:
    """a_prueba · activa · retirada (la decisión de Jhon manda sobre los números)."""
    if r.get("jhon") == "rechazada":
        return "retirada"
    if r.get("jhon") == "aprobada":
        return "activa"
    buenas = {c["pelicula"] for c in r.get("confirmaciones", [])}
    malas = {f["pelicula"] for f in r.get("fallos", [])}
    total = len(buenas | malas)
    if len(malas) >= MIN_FALLOS_RETIRO and len(malas) >= len(buenas):
        return "retirada"
    if len(buenas) >= MIN_PELICULAS and total and len(malas) / total <= MAX_FALLO:
        return "activa"
    return "a_prueba"


def proponer(tipo_escena: str, cuando: str, hacer: str, origen: dict, alcance: str = "general") -> str:
    """Crea una regla nueva (o devuelve la que ya existe con el mismo sentido). `origen` = {pelicula, segundo, nota}."""
    if tipo_escena not in TIPOS:
        raise ValueError(f"Tipo de escena desconocido: {tipo_escena}. Usa uno de: {', '.join(TIPOS)}.")
    if not cuando.strip() or not hacer.strip():
        raise ValueError("La regla necesita «cuándo» y «qué hacer».")
    ident = _slug(f"{tipo_escena} {cuando} {hacer}")
    with _cerrojo:
        reglas = _leer()
        if any(r["id"] == ident for r in reglas):
            return ident
        reglas.append({"id": ident, "tipo_escena": tipo_escena, "cuando": cuando.strip(), "hacer": hacer.strip(),
                       "alcance": alcance, "origen": origen, "confirmaciones": [], "fallos": [], "jhon": None,
                       "creada": _ahora()})
        _guardar(reglas)
    return ident


def registrar(ident: str, pelicula: str, acierto: bool, segundo: float | None = None, nota: str = "") -> str:
    """Anota que la regla funcionó (o falló) en una película. Devuelve el estado nuevo de la regla."""
    with _cerrojo:
        reglas = _leer()
        r = next((x for x in reglas if x["id"] == ident), None)
        if r is None:
            raise KeyError(f"No existe la regla {ident}.")
        lista = r["confirmaciones" if acierto else "fallos"]
        lista.append({"pelicula": pelicula, "segundo": segundo, "nota": nota, "cuando": _ahora()})
        r["estado"] = estado(r)
        _guardar(reglas)
        return r["estado"]


def decision_jhon(ident: str, aprobar: bool | None, pelicula: str | None = None, motivo: str = "") -> str:
    """✓/✗ de Jhon. Con `pelicula` la preferencia vale solo para esa película; sin ella, para el canal.
    `aprobar=None` quita la decisión y la regla vuelve a depender de las pruebas."""
    with _cerrojo:
        reglas = _leer()
        r = next((x for x in reglas if x["id"] == ident), None)
        if r is None:
            raise KeyError(f"No existe la regla {ident}.")
        if pelicula:
            r.setdefault("por_pelicula", {})[pelicula] = {"aprobada": aprobar, "motivo": motivo, "cuando": _ahora()}
        else:
            r["jhon"] = None if aprobar is None else ("aprobada" if aprobar else "rechazada")
            r["motivo_jhon"] = motivo
        r["estado"] = estado(r)
        _guardar(reglas)
        return r["estado"]


def vigentes(tipo_escena: str | None = None, pelicula: str | None = None) -> list[dict]:
    """Reglas que el guionista y el montaje deben aplicar: las activas, más las aprobadas para esta película,
    menos las que Jhon rechazó para esta película."""
    salida = []
    for r in _leer():
        if tipo_escena and r["tipo_escena"] != tipo_escena:
            continue
        local = (r.get("por_pelicula") or {}).get(pelicula) if pelicula else None
        if local is not None and local.get("aprobada") is False:
            continue
        if estado(r) == "activa" or (local and local.get("aprobada")):
            salida.append({**r, "estado": estado(r)})
    return salida


def todas() -> list[dict]:
    return [{**r, "estado": estado(r)} for r in _leer()]


def para_guion(tipo_escena: str | None = None, pelicula: str | None = None, limite: int = 12) -> str:
    """Las reglas vigentes en texto corto, para incluir en el pedido al guionista."""
    rs = sorted(vigentes(tipo_escena, pelicula), key=lambda r: -len({c["pelicula"] for c in r["confirmaciones"]}))
    return "\n".join(f"- Cuando {r['cuando']}: {r['hacer']}" for r in rs[:limite])
