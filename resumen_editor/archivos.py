"""Publicación de resultados que pueden quedar a medias al cerrar la aplicación."""
import hashlib
import json
import math
import os
import subprocess
import wave
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


@contextmanager
def temporal(destino: Path):
    destino.parent.mkdir(parents=True, exist_ok=True)
    ruta = destino.with_name(f".tmp-{uuid4().hex[:12]}{destino.suffix}")
    try:
        yield ruta
        os.replace(ruta, destino)
    finally:
        ruta.unlink(missing_ok=True)


def guardar_json(destino: Path, datos) -> None:
    with temporal(destino) as ruta:
        with ruta.open("w", encoding="utf-8") as archivo:
            json.dump(datos, archivo, ensure_ascii=False, indent=1)
            archivo.flush()
            os.fsync(archivo.fileno())


def huella(ruta: Path) -> str:
    with ruta.open("rb") as archivo:
        return hashlib.file_digest(archivo, "sha256").hexdigest()


def medios(ruta: Path) -> dict:
    proceso = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(ruta)],
        capture_output=True, text=True, check=True,
    )
    return json.loads(proceso.stdout)


def duracion_pista(datos: dict, tipo: str) -> float:
    for pista in datos.get("streams", []):
        if pista.get("codec_type") == tipo:
            valor = pista.get("duration")
            duracion = float(valor if valor not in (None, "N/A") else datos["format"]["duration"])
            if math.isfinite(duracion) and duracion > 0:
                return duracion
    raise ValueError(f"No hay una pista de {tipo} con duración válida.")


def verificar_av(ruta: Path, esperado: float = None) -> None:
    datos = medios(ruta)
    sonido = duracion_pista(datos, "audio")
    imagen = duracion_pista(datos, "video")
    if abs(sonido - imagen) > 0.075 or (esperado is not None and abs(sonido - esperado) > 0.075):
        raise ValueError(f"Duraciones incompatibles: imagen {imagen:.3f} s, voz {sonido:.3f} s.")


def decodificar(ruta: Path, *pistas: str) -> None:
    mapas = [arg for pista in pistas for arg in ("-map", pista)]
    subprocess.run(
        ["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-i", str(ruta), *mapas, "-f", "null", "-"],
        capture_output=True, check=True,
    )


def concatenar_pcm(pistas, destino: Path, *, frecuencia: int, canales: int, parar=None) -> None:
    """Une WAV de 16 bits con exactamente el número de muestras de cada pieza."""
    with wave.open(str(destino), "wb") as salida:
        salida.setparams((canales, 2, frecuencia, 0, "NONE", "not compressed"))
        for pista, restantes in pistas:
            if parar:
                parar()
            with wave.open(str(pista), "rb") as origen:
                if (origen.getnchannels(), origen.getsampwidth(), origen.getframerate()) != (canales, 2, frecuencia):
                    raise ValueError(f"Formato WAV inesperado en {pista.name}.")
                while restantes:
                    muestras = min(restantes, frecuencia)
                    datos = origen.readframes(muestras).ljust(muestras * canales * 2, b"\0")
                    salida.writeframesraw(datos)
                    restantes -= muestras
