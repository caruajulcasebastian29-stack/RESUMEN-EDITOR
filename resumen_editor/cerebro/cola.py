"""Cola de estudio: aprender de todos los resúmenes de una carpeta, uno detrás de otro, sin subirlos.

Hoy «Aprender» recibe un archivo subido por la ventana y estudia uno a la vez (si ya está estudiando,
rechaza el siguiente). Con esta cola, Jhon solo deja los MP4 en una carpeta (por ejemplo C:\\cnt): la app
los lee desde ahí, en orden, y cuando termina uno empieza el siguiente. No copia los videos.

- `agregar_carpeta(carpeta)` pone en la cola los MP4 que todavía no tienen ficha.
- `siguiente()` da el próximo pendiente; `terminado(ruta)` / `fallido(ruta, error)` lo sacan de la cola.
- `limpiar_audio(ruta)` borra la voz y la música separadas (WAV de cientos de MB) cuando la ficha ya está
  guardada: lo que se aprendió queda en la ficha y en la memoria.

La cola se guarda en disco (referencias/_cola.json): si se cierra la app, al volver sigue donde iba.
El servidor es quien la recorre (docs/19, contrato para Codex).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from pathlib import Path

DATOS = Path(os.environ.get("RESUMEN_EDITOR_DATOS", Path.home() / "Documents" / "Resumen Editor"))
FICHAS = DATOS / "referencias"
ARCHIVO = FICHAS / "_cola.json"
EXTENSIONES = {".mp4", ".mkv", ".mov", ".webm"}
_candado = threading.Lock()


def ident(video: Path) -> str:
    """Separa fuentes homónimas y versiones reemplazadas de un archivo."""
    ruta = Path(video).resolve()
    st = ruta.stat()
    identidad = f"{os.path.normcase(str(ruta))}\0{st.st_size}\0{st.st_mtime_ns}"
    return "carpeta-" + hashlib.sha256(identidad.encode()).hexdigest()[:32]


def _leer() -> dict:
    try:
        d = json.loads(ARCHIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    return {"pendientes": d.get("pendientes", []), "hechos": d.get("hechos", []), "fallidos": d.get("fallidos", {})}


def _guardar(d: dict) -> None:
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARCHIVO.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ARCHIVO)


def ya_estudiado(video: Path) -> bool:
    return (FICHAS / ident(video) / "ficha.json").is_file()


def _orden(p: Path):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.name.lower())]


def agregar_carpeta(carpeta: Path) -> dict:
    """Pone en la cola los videos de la carpeta (sin entrar en subcarpetas) que aún no tienen ficha."""
    carpeta = Path(carpeta).resolve()
    if not carpeta.is_dir():
        raise FileNotFoundError(f"No se encuentra la carpeta: {carpeta}")
    videos = sorted((p for p in carpeta.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONES), key=_orden)
    with _candado:
        d = _leer()
        en_cola = set(d["pendientes"])
        nuevos, saltados = [], []
        for v in videos:
            v = v.resolve()
            ruta = str(v)
            if ya_estudiado(v) or ruta in en_cola:
                saltados.append(v.name)
                continue
            d["pendientes"].append(ruta)
            en_cola.add(ruta)
            d["fallidos"].pop(ruta, None)
            nuevos.append(v.name)
        _guardar(d)
    return {"agregados": nuevos, "saltados": saltados, "pendientes": len(d["pendientes"])}


def en_cola(ruta: Path) -> bool:
    with _candado:
        return str(ruta.resolve()) in _leer()["pendientes"]


def siguiente() -> Path | None:
    """El próximo video pendiente que todavía existe (los que ya no están pasan a «fallidos»)."""
    with _candado:
        d = _leer()
        while d["pendientes"]:
            ruta = Path(d["pendientes"][0])
            if ruta.is_file():
                if ya_estudiado(ruta):
                    _sacar(ruta, d)
                    if str(ruta) not in d["hechos"]:
                        d["hechos"].append(str(ruta))
                    _guardar(d)
                    continue
                return ruta
            d["fallidos"][str(ruta)] = "El archivo ya no está en la carpeta."
            d["pendientes"].pop(0)
            _guardar(d)
        return None


def _sacar(ruta: Path, d: dict) -> None:
    d["pendientes"] = [p for p in d["pendientes"] if p != str(ruta)]


def terminado(ruta: Path) -> None:
    with _candado:
        d = _leer()
        _sacar(ruta, d)
        if str(ruta) not in d["hechos"]:
            d["hechos"].append(str(ruta))
        d["fallidos"].pop(str(ruta), None)
        _guardar(d)


def fallido(ruta: Path, error: str) -> None:
    """Lo saca de la cola para que no trabe a los demás; queda en «fallidos» para reintentarlo."""
    with _candado:
        d = _leer()
        _sacar(ruta, d)
        d["fallidos"][str(ruta)] = str(error)[:500]
        _guardar(d)


def reintentar_fallidos() -> int:
    with _candado:
        d = _leer()
        n = 0
        for ruta in list(d["fallidos"]):
            if ruta not in d["pendientes"]:
                d["pendientes"].append(ruta)
                n += 1
        d["fallidos"] = {}
        _guardar(d)
    return n


def vaciar() -> None:
    """Cancela lo pendiente (lo ya estudiado no se toca)."""
    with _candado:
        d = _leer()
        d["pendientes"] = []
        _guardar(d)


def limpiar_audio(ruta: Path, *, video_id: str | None = None) -> int:
    """Borra voz.wav y musica.wav del estudio de ese video, solo si su ficha ya está guardada.
    Devuelve los bytes liberados."""
    carpeta = FICHAS / (video_id or ident(ruta))
    if not (carpeta / "ficha.json").is_file():
        return 0
    libres = 0
    for nombre in ("voz.wav", "musica.wav"):
        f = carpeta / nombre
        if f.is_file():
            libres += f.stat().st_size
            f.unlink()
    return libres


def estado() -> dict:
    d = _leer()
    return {"pendientes": [Path(p).name for p in d["pendientes"]], "hechos": len(d["hechos"]),
            "fallidos": {Path(p).name: e for p, e in d["fallidos"].items()}}
