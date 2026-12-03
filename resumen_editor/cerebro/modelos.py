"""Modelos que la app descarga sola la primera vez (todos gratuitos, desde las publicaciones de sherpa-onnx).

Se guardan en la carpeta de datos de la app; si ya están, no se vuelven a bajar.
"""
from __future__ import annotations

import os
import shutil
import tarfile
import threading
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

CARPETA = Path(os.environ.get("RESUMEN_EDITOR_MODELOS", Path.home() / "modelos"))
BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download"

CATALOGO = {
    # nombre: (url, archivo o carpeta que debe existir al terminar)
    "whisper": (f"{BASE}/asr-models/sherpa-onnx-whisper-turbo.tar.bz2", "sherpa-onnx-whisper-turbo"),
    "vad": (f"{BASE}/asr-models/silero_vad.onnx", "silero_vad.onnx"),
    "segmentacion": (f"{BASE}/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2",
                     "sherpa-onnx-pyannote-segmentation-3-0"),
    "huella_voz": (f"{BASE}/speaker-recongition-models/wespeaker_en_voxceleb_resnet34_LM.onnx",
                   "wespeaker_en_voxceleb_resnet34_LM.onnx"),
    # qué se oye: risas, gritos, golpes, ánimo de la música (527 clases de AudioSet)
    "sonidos": (f"{BASE}/audio-tagging-models/sherpa-onnx-ced-mini-audio-tagging-2024-04-19.tar.bz2",
                "sherpa-onnx-ced-mini-audio-tagging-2024-04-19"),
    # caras en pantalla, para saber si la toma es primer plano o plano general (OpenCV, YuNet)
    "caras": ("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/"
              "face_detection_yunet_2023mar.onnx", "face_detection_yunet_2023mar.onnx"),
    "piper_es": (f"{BASE}/tts-models/vits-piper-es_ES-davefx-medium.tar.bz2", "vits-piper-es_ES-davefx-medium"),
}

_descarga = threading.Lock()


def _completo(ruta: Path, nombre: str) -> bool:
    def util(p):
        return p.is_file() and p.stat().st_size > 1024

    if ruta.is_file():
        return util(ruta)
    if nombre == "whisper":
        return all(any(util(p) for p in ruta.glob(f"*{parte}*.{extension}"))
                   for parte, extension in (("encoder", "onnx"), ("decoder", "onnx"), ("tokens", "txt")))
    if nombre == "piper_es" and (not (ruta / "tokens.txt").is_file() or not (ruta / "espeak-ng-data").is_dir()):
        return False
    return any(util(p) for p in ruta.glob("**/*.onnx"))


def ruta(nombre: str, aviso=None) -> Path:
    url, final = CATALOGO[nombre]
    destino = CARPETA / final
    def progreso(bloques, tam, total):
        if aviso and total > 0:
            aviso(f"Descargando modelo {nombre}", min(100, 100 * bloques * tam / total))

    with _descarga:
        if _completo(destino, nombre):
            return destino
        CARPETA.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="modelo-", dir=CARPETA) as carpeta:
            carpeta = Path(carpeta)
            temporal = carpeta / "descarga"
            urllib.request.urlretrieve(url, temporal, progreso)
            if url.endswith(".tar.bz2"):
                with tarfile.open(temporal) as t:
                    t.extractall(carpeta, filter="data")
            else:
                temporal.rename(carpeta / final)
            nuevo = carpeta / final
            if not _completo(nuevo, nombre):
                raise ValueError(f"La descarga de {nombre} no contiene todos sus archivos válidos.")
            incompleto = None
            if destino.exists():
                incompleto = CARPETA / f".incompleto-{uuid4().hex}"
                destino.replace(incompleto)
            try:
                nuevo.replace(destino)
            except Exception:
                if incompleto is not None:
                    incompleto.replace(destino)
                raise
            if incompleto is not None:
                if incompleto.is_dir():
                    shutil.rmtree(incompleto)
                else:
                    incompleto.unlink()
    return destino
