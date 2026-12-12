"""Ajustes de una sola frase sobre tramos comprobados del montaje."""
from __future__ import annotations

import math
import shutil

from . import archivos


def _tramo(datos):
    if (not isinstance(datos, (tuple, list)) or len(datos) != 2
            or any(type(t) not in (int, float) or not math.isfinite(t) for t in datos)
            or not 0 <= datos[0] < datos[1]):
        raise ValueError("Marca un inicio y un fin válidos.")
    return list(datos)


def validar(datos):
    if not isinstance(datos, dict):
        raise ValueError("Selecciona un intervalo para la frase.")
    toma = _tramo(datos.get("toma"))
    pausa = datos.get("pausa")
    return {"toma": toma, "pausa": _tramo(pausa) if pausa is not None else None}


def _contenido(desde, hasta, fuentes, excluidos):
    return (any(a - 1e-6 <= desde and hasta <= b + 1e-6 for a, b in fuentes)
            and not any(min(hasta, x["fin"]) - max(desde, x["inicio"]) > 1e-6 for x in excluidos))


def resolver(frase, datos, duracion, excluidos, fondo, fps, *, elector=None, dur_voz=None, reservar=False):
    """El margen indicado debe cubrir la locución y conservar la acción protegida."""
    datos = validar(datos)
    fuentes = frase.fuentes or [frase.fuente]
    a, b = datos["toma"]
    if frase.ancla and elector is not None:
        marca = frase.ancla
        if dur_voz is not None and marca["voz"] + marca["fin"] - marca["inicio"] > dur_voz + 1e-6:
            raise ValueError("La acción imprescindible no cabe en la voz. Acorta la marca o ajusta su momento.")
        trozos = elector.elegir(fuentes, frase.hablado, duracion, reservar=reservar, ancla=marca,
                                toma_preferida=(a, b))
    else:
        inicio = a
        if frase.ancla:
            marca = frase.ancla
            inicio = marca["inicio"] - marca["voz"]
            if (marca["fin"] > inicio + duracion + 1e-6
                    or not a - 1e-6 <= inicio or inicio + duracion > b + 1e-6):
                raise ValueError("La toma no cubre el momento imprescindible sincronizado con la voz.")
        fin = inicio + duracion
        if fin > b + 1e-6 or not _contenido(inicio, fin, fuentes, excluidos):
            raise ValueError("La toma no cubre la duración de la frase dentro de sus imágenes comprobadas.")
        trozos = [(inicio, fin)]
    pausa = None
    if datos["pausa"]:
        if fondo is None:
            raise ValueError("Falta una pista limpia y sincronizada para conservar el sonido original.")
        ini, termina = datos["pausa"]
        cuadros = math.floor((termina - ini) * fps + 1e-8)
        if not math.ceil(.25 * fps) <= cuadros <= 4 * fps:
            raise ValueError("Marca entre 0,25 y 4 segundos de imagen con sonido original.")
        termina = ini + cuadros / fps
        if not _contenido(ini, termina, fuentes, excluidos):
            raise ValueError("La pausa debe estar dentro de las imágenes comprobadas de la frase.")
        if ini < trozos[-1][1] - 1e-6:
            raise ValueError("La imagen del sonido debe venir después de la toma narrada.")
        pausa = (ini, termina, cuadros)
    return trozos, pausa


def guardar_audio(p, origen):
    with archivos.temporal(p.dir / "sonido/original.audio") as temporal:
        with temporal.open("wb") as salida:
            shutil.copyfileobj(origen, salida)
        medio = archivos.medios(temporal)
        if any(x.get("codec_type") == "video" and not x.get("disposition", {}).get("attached_pic")
               for x in medio.get("streams", [])):
            raise ValueError("Selecciona un archivo que contenga solo audio.")
        duracion = archivos.duracion_pista(medio, "audio")
        huella = archivos.huella(temporal)
    return duracion, huella


def segundo_audio(ini, fin, clips):
    """Traslada segundos del recorte al máster limpio únicamente si el intervalo es continuo."""
    if clips is None:
        return ini
    cursor = ini
    origen = None
    for clip in clips:
        a, b = max(ini, clip["inicio"]), min(fin, clip["fin"])
        if b <= a:
            continue
        pelicula = clip["pelicula"][0] + a - clip["inicio"]
        if (clip.get("congelado") or abs(a - cursor) > 1e-6
                or (origen is not None and abs(pelicula - (origen + a - ini)) > 1e-6)):
            break
        if origen is None:
            origen = pelicula
        cursor = b
        if abs(cursor - fin) <= 1e-6:
            return origen
    raise ValueError("La pausa cruza un empalme que no es continuo en la película. Marca un tramo dentro de una toma.")


def propuestas(p):
    datos = p._registro("entender/cortes-propuestos.json")
    guion = p.dir / "guion.json"
    if (datos.get("version") != 1 or not guion.is_file()
            or datos.get("huella_guion") != archivos.huella(guion) or not isinstance(datos.get("propuestas"), list)):
        return []
    salida = []
    for e in datos["propuestas"]:
        if not isinstance(e, dict) or type(e.get("frase_id")) is not int or e["frase_id"] <= 0:
            continue
        try:
            toma = _tramo([e.get("inicio"), e.get("fin")])
        except ValueError:
            continue
        salida.append({"frase_id": e["frase_id"], "toma": toma, "motivo": str(e.get("motivo", ""))[:700]})
    return salida


def firma_vista(p, numero):
    """Una aprobación previa solo vale para la voz y el montaje que se previsualizaron."""
    requeridos = ("guion.json", "resumen.mp4", "limpieza.json", f"voz/{numero:03d}.wav",
                  "entender/tomas.json", "entender/diagnostico.json", "origen.mp4")
    opcionales = ("paquete-labs.json", "cortes-mudos.mp4", "fondo.wav", "ajustes-cortes.json", "sonido/original.audio")
    return {nombre: archivos.huella(p.dir / nombre) for nombre in
            (*requeridos, *(n for n in opcionales if (p.dir / n).is_file()))}
