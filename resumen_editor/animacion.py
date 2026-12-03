"""Actuación 2D por capas con los renders originales del mapache."""
from __future__ import annotations

import json
import math
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps, ImageStat

from . import archivos
from .config import RAIZ

FPS = 30
RECURSOS = RAIZ / "recursos" / "mapache_render"
VISTAS = ("frente", "tres_cuartos_izquierda", "perfil_izquierdo", "posterior_izquierdo",
          "espalda", "posterior_derecho", "perfil_derecho", "tres_cuartos_derecha")
RENDERIZADO = {"tranquilo": 0, "burla": 1, "sorpresa": 1, "frustrado": 2, "furioso": 2,
               "groseria": 2, "remate": 3}
# Las coordenadas se miden en la celda, antes de quitar el margen transparente.
BOCAS_RETRATO = ((.375, .272, .65, .326), (.43, .278, .69, .358),
                 (.44, .295, .74, .425), (.402, .296, .64, .358))
BOCAS_GIRO = {0: (.35, .218, .64, .302), 1: (.30, .216, .57, .306), 7: (.44, .208, .72, .30)}
OJOS_RETRATO = (
    ((.355, .18, .495, .246), (.527, .157, .657, .226)),
    ((.352, .19, .501, .259), (.52, .146, .671, .222)),
    ((.402, .228, .540, .274), (.574, .193, .696, .259)),
    ((.35, .216, .489, .266), (.532, .197, .665, .258)),
)
ANCLA_ROSTRO = (.58, .57, .58, .55, .34, .60)
BOCAS_REACCION = ((.32, .328, .54, .407), (.462, .333, .68, .475))
VOCALES = {"A": (0, .2), "B": (.22, .90), "C": (.60, .65), "D": (1, .88), "E": (.61, .38),
           "F": (.44, .63), "G": (.15, .53), "H": (.67, .74), "X": (0, 0)}


def ejecutable() -> str | None:
    nombre = shutil.which("rhubarb")
    if nombre:
        return nombre
    incluido = RAIZ.parent / "rhubarb" / "rhubarb.exe"
    return str(incluido) if incluido.is_file() else None


@lru_cache(maxsize=12)
def _pose(hoja, columnas, filas, indice, boca=None):
    with Image.open(RECURSOS / f"{hoja}.webp") as imagen:
        col, fila = indice % columnas, indice // columnas
        x0, x1 = (round(imagen.width * p / columnas) for p in (col, col + 1))
        y0, y1 = (round(imagen.height * p / filas) for p in (fila, fila + 1))
        figura = imagen.crop((x0, y0, x1, y1)).convert("RGBA")
    alfa = figura.getchannel("A")
    borde = alfa.point(lambda p: 255 if p > 42 else 0).getbbox()
    if borde is None or alfa.getextrema()[0] != 0:
        raise ValueError(f"El render {hoja} no contiene una silueta con fondo transparente.")
    def normalizar(caja):
        return tuple((v * figura.size[i % 2] - borde[i % 2]) / (borde[i % 2 + 2] - borde[i % 2])
                     for i, v in enumerate(caja))

    ojos = tuple(normalizar(caja) for caja in OJOS_RETRATO[indice]) if hoja == "interpretacion" else ()
    return figura.crop(borde), normalizar(boca) if boca else None, ojos


def vista(nombre: str) -> Image.Image:
    """Devuelve una silueta de cuerpo entero con su alfa original."""
    indice = VISTAS.index(nombre)
    return _pose("giro", 4, 2, indice)[0].copy()


def _deformar(figura, caja, sx, sy):
    if caja is None:
        return figura
    box = tuple(round(v * figura.size[i % 2]) for i, v in enumerate(caja))
    x, y, x1, y1 = box
    w, h = x1 - x, y1 - y
    if min(w, h) < 5:
        return figura
    deformada = figura.transform((w, h), Image.Transform.AFFINE,
                                 (1 / sx, 0, x + w * .5 * (1 - 1 / sx),
                                  0, 1 / sy, y + h * .42 * (1 - 1 / sy)),
                                 Image.Resampling.BICUBIC)
    mascara = Image.new("L", (w, h))
    borde = max(1, min(w, h) // 9)
    ImageDraw.Draw(mascara).ellipse((borde, borde, w - borde - 1, h - borde - 1), fill=255)
    mascara = mascara.filter(ImageFilter.GaussianBlur(max(.6, borde / 3)))
    resultado = figura.copy()
    resultado.paste(deformada, box[:2], mascara)
    return resultado


def esquina_segura(video: Path, comienzo: float, fin: float, tamano, avatar) -> str | None:
    """Solo permite esquinas superiores libres en varias muestras de la acción."""
    from .cerebro import encuadre, modelos

    nombre = modelos.CATALOGO["caras"][1]
    if not modelos._completo(modelos.CARPETA / nombre, "caras"):
        return None
    import cv2

    ancho, _ = tamano
    w, h = avatar
    margen = max(8, round(ancho * .025))
    posibles = [ancho - w - margen, margen]
    cap = cv2.VideoCapture(str(video))
    try:
        detector = encuadre._detector()
        for frac in (.05, .25, .5, .75, .93):
            cap.set(cv2.CAP_PROP_POS_MSEC, (comienzo + frac * (fin - comienzo)) * 1000)
            ok, cuadro = cap.read()
            if not ok:
                return None
            detector.setInputSize((cuadro.shape[1], cuadro.shape[0]))
            _, caras = detector.detect(cuadro)
            if caras is not None:
                posibles = [x for x in posibles if all(
                    fx + fw + margen < x or fx - margen > x + w or fy - margen > margen + h
                    or fy + fh + margen < margen for fx, fy, fw, fh, *_ in caras)]
            if not posibles:
                return None
    finally:
        cap.release()
    return f"{posibles[0]}:{margen}"


def _luz_local(archivo: Path | None) -> float:
    if archivo is None:
        return .88
    with Image.open(archivo) as imagen:
        luz = ImageStat.Stat(imagen.convert("L").resize((32, 18))).mean[0] / 255
    return min(1, .69 + luz * .37)


def _alfa(figura, factor):
    figura = figura.copy()
    figura.putalpha(figura.getchannel("A").point(lambda a: round(a * factor)))
    return figura


def _momentos(claves, duracion):
    """Encuentra una respiración interna y un acento abierto cerca del final."""
    pausas = [(c["start"], c["end"]) for c in claves
              if c["value"] == "X" and .21 * duracion <= c["start"] <= .78 * duracion
              and c["end"] - c["start"] >= .18]
    pausa = max(pausas, key=lambda p: p[1] - p[0], default=(0., 0.))
    candidatos = [c for c in claves if max(.66 * duracion, pausa[1] + .15) < c["start"] < duracion - .13
                  and VOCALES.get(c["value"], (0, 0))[0] >= .60]
    acento = max(candidatos, key=lambda c: VOCALES[c["value"]][0] * (c["end"] - c["start"]), default=None)
    golpe = (acento["start"], min(acento["start"] + .19, acento["end"] + .035)) if acento else (0., 0.)
    return pausa, golpe


def _fotogramas(tamano, duracion, claves, modo, emocion, orientacion, luz):
    ancho, alto = tamano
    plano = modo == "plano"
    indice = RENDERIZADO.get(emocion, 0)
    if plano:
        with Image.open(RECURSOS / "set.webp") as set_:
            fondo = ImageOps.fit(set_.convert("RGBA"), tamano)
        estados = {}
        actuacion_larga = indice == 2 and duracion >= 2.4
        pausa, golpe = _momentos(claves, duracion) if actuacion_larga else ((0., 0.), (0., 0.))
        for tipo in ({1, 2, 4, 5} if actuacion_larga else {3, 4} if indice == 3 else {indice}):
            if tipo >= 4:
                figura, boca, ojos = _pose("reacciones", 2, 1, tipo - 4, BOCAS_REACCION[tipo - 4])
            else:
                figura, boca, ojos = _pose("interpretacion", 2, 2, tipo, BOCAS_RETRATO[tipo])
            figura = ImageEnhance.Contrast(figura).enhance(1.10)
            figura = ImageEnhance.Sharpness(figura).enhance(1.17)
            estados[tipo] = (figura, boca, ojos)
    else:
        turno = 7 if orientacion == "derecha" else 1
        figura, boca, ojos = _pose("giro", 4, 2, turno, BOCAS_GIRO[turno])
        fondo = Image.new("RGBA", tamano)
        figura = ImageEnhance.Brightness(figura).enhance(luz)
    cantidad = max(1, math.ceil(duracion * FPS))
    k = 0
    a = b = 0.0
    gesto = 0.0
    for n in range(cantidad):
        t = n / FPS
        while k + 1 < len(claves) and claves[k + 1]["start"] <= t:
            k += 1
        activo = claves and claves[k]["start"] <= t < claves[k]["end"]
        sa, sb = VOCALES.get(claves[k]["value"], (0, 0)) if activo else (0, 0)
        a += .65 * (sa - a)
        b += .60 * (sb - b)
        gesto += .22 * (sa - gesto)
        if plano:
            tipo = indice
            if actuacion_larga:
                if pausa[0] <= t < pausa[1]:
                    tipo = 4
                elif golpe[0] <= t < golpe[1]:
                    tipo = 5
                elif t < min(duracion * .27, pausa[0] if pausa[0] else duracion):
                    tipo = 1
            elif indice == 3 and claves and claves[0]["value"] == "X" and t < min(.23, claves[0]["end"]):
                tipo = 4
            figura, boca, ojos = estados[tipo]
            escalas = ((1.51, 1.56), (1.48, 1.52), (1.79, 1.85), (2.10, 2.12), (1.72, 1.72), (2.09, 2.12))
            tamanos = escalas[tipo]
        else:
            tipo = 0
            tamanos = (.88, .92)
        avance = min(1.0, t / max(.65, duracion * .76))
        movimiento = avance * avance * (3 - 2 * avance)
        escala = tamanos[0] + (tamanos[1] - tamanos[0]) * movimiento
        escala *= 1 + .007 * math.sin(t * 3.4)
        h = max(2, round(alto * escala))
        w = max(2, round(figura.width * h / figura.height))
        if tipo == 2:
            mandibula = .50 + a * .61
        elif tipo in (4, 5):
            mandibula = 1.0
        else:
            mandibula = .92 + a * .32
        personaje = _deformar(figura, boca, .98 + b * .05, mandibula)
        if ojos and duracion > 1.3:
            distancia = min(abs(t - min(duracion * .52, 2.2)), abs(t - 4.4))
            cierre = max(0.0, 1 - distancia / .085)
            if cierre:
                for ojo in ojos:
                    personaje = _deformar(personaje, ojo, 1.0, 1 - cierre * .43)
        personaje = personaje.resize((w, h), Image.Resampling.LANCZOS)
        inclinacion = .12 * math.sin(t * 2.2)
        inclinacion += gesto * {0: .30, 1: 1.1, 2: -1.1, 3: .18, 4: .12, 5: -1.25}[tipo]
        personaje = personaje.rotate(inclinacion, Image.Resampling.BICUBIC, expand=True)
        if plano:
            x = round(ancho * .52 - personaje.width * ANCLA_ROSTRO[tipo])
            altura = .045 if tipo in (0, 1) else -.05 if tipo in (4, 5) else .015
            if tipo in (1, 2):
                altura -= .012 * gesto
            y = round(alto * altura) - (personaje.height - h) // 2
        else:
            x = (ancho - personaje.width) // 2
            y = alto - personaje.height - round(alto * .036)
            entrada = min(1.0, (t + .03) / .18)
            salida = min(1.0, (duracion - t) / .15)
            personaje = _alfa(personaje, max(0, min(entrada, salida)))
        marco = fondo.copy()
        if plano:
            alfa = personaje.getchannel("A").filter(ImageFilter.GaussianBlur(max(2, alto * .026)))
            sombra = Image.new("RGBA", personaje.size, (10, 12, 14, 0))
            sombra.putalpha(alfa.point(lambda p: round(.29 * p)))
            marco.alpha_composite(sombra, (x + round(alto * .04), y + round(alto * .018)))
        marco.alpha_composite(personaje, (x, y))
        yield marco


def inserto(voz: Path, emocion: str, tamano, destino: Path, *, modo: str,
            orientacion: str = "izquierda", referencia_luz: Path | None = None) -> Path:
    if modo not in {"plano", "esquina"}:
        raise ValueError("Elige un plano propio o una aparición en esquina.")
    rhubarb = ejecutable()
    if not rhubarb:
        raise RuntimeError("Falta Rhubarb para sincronizar el mapache.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="mapache-", dir=destino.parent) as tmp:
        carpeta = Path(tmp)
        tiempos = carpeta / "boca.json"
        proceso = subprocess.run([rhubarb, "-r", "phonetic", "-f", "json", "-o", str(tiempos), str(voz)],
                                 capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proceso.returncode:
            raise RuntimeError("Rhubarb no pudo sincronizar al mapache: " + proceso.stderr[-420:])
        claves = json.loads(tiempos.read_text(encoding="utf-8"))["mouthCues"]
        duracion = archivos.duracion_pista(archivos.medios(voz), "audio")
        luz = _luz_local(referencia_luz) if modo == "esquina" else 1
        with archivos.temporal(destino) as salida, (carpeta / "ffmpeg.log").open("w+b") as errores:
            ancho, alto = tamano
            cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{ancho}x{alto}",
                   "-r", str(FPS), "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", str(salida)]
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errores) as render:
                try:
                    for marco in _fotogramas(tamano, duracion, claves, modo, emocion, orientacion, luz):
                        render.stdin.write(marco.tobytes())
                except BrokenPipeError:
                    pass
                finally:
                    try:
                        render.stdin.close()
                    except BrokenPipeError:
                        pass
                if render.wait():
                    errores.seek(0)
                    raise RuntimeError("FFmpeg no pudo renderizar el mapache: " + errores.read().decode("utf-8", "replace")[-560:])
    return destino
