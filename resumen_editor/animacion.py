"""Render 2D opcional con las poses del mapache y el WAV de la frase."""
from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from . import archivos
from .config import RAIZ

FPS = 30
POSES = RAIZ / "recursos" / "mapache3d" / "mapache-poses"
POR_EMOCION = {"burla": "06_sonrisa.png", "remate": "06_sonrisa.png", "furioso": "09_furioso.png",
               "groseria": "09_furioso.png", "frustrado": "09_furioso.png", "sorpresa": "06_sonrisa.png"}
BOCA = {"A": 0.02, "B": 0.10, "C": 0.28, "D": 0.48, "E": 0.32, "F": 0.24, "G": 0.08, "H": 0.34, "X": 0}
POSICION_BOCA = {"01_frente.png": (.37, .228, .62, .288), "06_sonrisa.png": (.50, .282, .83, .367),
                "09_furioso.png": (.43, .287, .68, .385)}


def ejecutable() -> str | None:
    encontrado = shutil.which("rhubarb")
    if encontrado:
        return encontrado
    incluido = RAIZ.parent / "rhubarb" / "rhubarb.exe"
    return str(incluido) if incluido.is_file() else None


def _mandibula(pose, nombre, apertura):
    if not apertura:
        return pose
    w, h = pose.size
    x1, y1, x2, y2 = POSICION_BOCA[nombre]
    caja = (round(x1 * w), round(y1 * h), round(x2 * w), round(y2 * h))
    boca = pose.crop(caja)
    ancho, alto = boca.size
    if min(ancho, alto) < 4:
        return pose
    cambio = max(1, round(alto * (1 + apertura * .65)))
    boca = boca.resize((ancho, cambio), Image.Resampling.BICUBIC)
    mascara = Image.new("L", boca.size)
    ImageDraw.Draw(mascara).ellipse((0, 0, ancho - 1, cambio - 1), fill=255)
    mascara = mascara.filter(ImageFilter.GaussianBlur(max(1, alto // 10)))
    salida = pose.copy()
    salida.paste(boca, caja[:2], mascara)
    return salida


def esquina_segura(video: Path, comienzo: float, fin: float, tamano, avatar) -> str | None:
    """Revisa caras en varias muestras, dentro de las dos esquinas superiores."""
    from .cerebro import encuadre, modelos

    nombre = modelos.CATALOGO["caras"][1]
    if not modelos._completo(modelos.CARPETA / nombre, "caras"):
        return None
    import cv2

    ancho, alto = tamano
    w, h = avatar
    margen = max(8, round(ancho * 0.025))
    posiciones = [ancho - w - margen, margen]
    cap = cv2.VideoCapture(str(video))
    try:
        for fraccion in (0.05, 0.25, 0.5, 0.75, 0.95):
            cap.set(cv2.CAP_PROP_POS_MSEC, (comienzo + fraccion * (fin - comienzo)) * 1000)
            ok, cuadro = cap.read()
            if not ok:
                return None
            detector = encuadre._detector()
            detector.setInputSize((cuadro.shape[1], cuadro.shape[0]))
            _, caras = detector.detect(cuadro)
            if caras is not None:
                posiciones = [x for x in posiciones if all(
                    fx + fw + margen < x or fx - margen > x + w or fy - margen > margen + h
                    or fy + fh + margen < margen for fx, fy, fw, fh, *_ in caras)]
            if not posiciones:
                return None
    finally:
        cap.release()
    return f"{posiciones[0]}:{margen}"


def inserto(voz: Path, emocion: str, tamano, destino: Path, fondo: Path | None = None) -> Path:
    rhubarb = ejecutable()
    if not rhubarb:
        raise RuntimeError("No está Rhubarb. Repara la instalación o desactiva el mapache para continuar.")
    W, H = tamano
    with TemporaryDirectory(prefix="mapache-", dir=destino.parent) as tmp:
        carpeta = Path(tmp)
        tiempos = carpeta / "boca.json"
        proceso = subprocess.run([rhubarb, "-r", "phonetic", "-f", "json", "-o", str(tiempos), str(voz)],
                                 capture_output=True, text=True)
        if proceso.returncode:
            raise RuntimeError("Rhubarb no pudo sincronizar la voz del mapache: " + proceso.stderr[-360:])
        datos = json.loads(tiempos.read_text(encoding="utf-8"))
        dur = archivos.duracion_pista(archivos.medios(voz), "audio")
        claves = datos["mouthCues"]
        nombre_pose = POR_EMOCION.get(emocion, "01_frente.png")
        with Image.open(POSES / nombre_pose) as imagen:
            pose = ImageOps.contain(imagen.convert("RGBA"), (int(W * .85), int(H * .85)))
        if not fondo:
            mascara = Image.new("L", pose.size)
            ImageDraw.Draw(mascara).rounded_rectangle((0, 0, pose.width - 1, pose.height - 1),
                                                     radius=max(2, pose.width // 10), fill=255)
            pose.putalpha(mascara)
        if fondo:
            with Image.open(fondo) as imagen:
                base = ImageOps.fit(imagen.convert("RGBA"), (W, H)).filter(ImageFilter.GaussianBlur(max(2, W / 80)))
        else:
            base = Image.new("RGBA", (W, H))
        k = 0
        for cuadro in range(max(1, math.ceil(dur * FPS))):
            t = cuadro / FPS
            while k + 1 < len(claves) and claves[k + 1]["start"] <= t:
                k += 1
            apertura = BOCA.get(claves[k]["value"], 0) if claves and t < claves[k]["end"] else 0
            reaccion = round(apertura * H * 0.045)
            marco = base.copy()
            mirada = _mandibula(pose, nombre_pose, apertura)
            marco.alpha_composite(mirada, ((W - pose.width) // 2, (H - pose.height) // 2 - reaccion))
            marco.save(carpeta / f"{cuadro:04}.png")
        with archivos.temporal(destino) as temporal:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i",
                            str(carpeta / "%04d.png"), "-c:v", "qtrle", "-pix_fmt", "argb", str(temporal)],
                           capture_output=True, check=True)
    return destino
