"""Alinea el WAV definitivo con la frase usando los tiempos nativos de Whisper."""
from difflib import SequenceMatcher
from functools import lru_cache
import re
import subprocess
import unicodedata

import numpy as np

from . import modelos


@lru_cache(maxsize=1)
def _reconocedor(directorio):
    import sherpa_onnx
    return sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=str(next(directorio.glob("*encoder*.onnx"))),
        decoder=str(next(directorio.glob("*decoder*.onnx"))),
        tokens=str(next(directorio.glob("*tokens*.txt"))), language="es",
        num_threads=4, enable_token_timestamps=True,
    )


def _normal(texto):
    latino = unicodedata.normalize("NFKD", texto.casefold())
    return re.findall(r"[a-z0-9]+", "".join(c for c in latino if not unicodedata.combining(c)))


def medir(wav, texto, duracion):
    # El Whisper normal sirve para transcribir. Sus pesos no necesariamente
    # exponen el tensor de atención requerido para medir palabras.
    modelo = modelos.CARPETA / "sherpa-onnx-whisper-con-atencion"
    if not modelos._completo(modelo, "whisper") or duracion < 0.7:
        return None
    salida = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(wav), "-ar", "16000", "-ac", "1",
                            "-f", "f32le", "-"], capture_output=True, check=True)
    rec = _reconocedor(modelo)
    stream = rec.create_stream()
    stream.accept_waveform(16000, np.frombuffer(salida.stdout, dtype="<f4").copy())
    rec.decode_stream(stream)
    resultado = stream.result
    esperado = _normal(texto)
    if not esperado or SequenceMatcher(None, esperado, _normal(resultado.text)).ratio() < 0.66:
        return None
    finales = []
    tokens = resultado.tokens
    tiempos = resultado.timestamps
    if len(tokens) != len(tiempos):
        return None
    for i in range(1, len(tokens)):
        valor = float(tiempos[i])
        if tokens[i].startswith((" ", "▁", "Ġ")) and 0.06 < valor < duracion:
            finales.append(valor)
    return sorted(set(finales)) or None
