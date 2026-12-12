"""Exportación portátil con imagen por frase, locución, subtítulos y OpenTimelineIO."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile

from . import archivos, kdenlive, montaje
from .guion import cargar
from .montaje import FPS, _cuadros as montaje_cuadros

MUESTRAS = 48000


def _tipo(schema, **valores):
    return {"OTIO_SCHEMA": schema, **valores}


def _rango(inicio, duracion):
    return _tipo("TimeRange.1", start_time=_tipo("RationalTime.1", value=inicio, rate=FPS),
                 duration=_tipo("RationalTime.1", value=duracion, rate=FPS))


def _clip(nombre, url, cuadros, metadata, *, inicio=0, total=None):
    return _tipo("Clip.1", name=nombre, metadata=metadata, source_range=_rango(inicio, cuadros), effects=[], markers=[],
                 media_reference=_tipo("ExternalReference.1", name="", metadata={}, target_url=url,
                                       available_range=_rango(0, total if total is not None else cuadros)))


def _planos_editables(frase, archivo, meta, cuadros):
    """Conserva los límites internos de las tomas sin duplicar cada archivo de imagen."""
    bordes = {0, cuadros}
    reloj = 0.0
    for a, b in meta["trozos"][:-1]:
        reloj += b - a
        corte = round(reloj * FPS)
        if 0 < corte < cuadros:
            bordes.add(corte)
    inserto = meta.get("intervalo_mapache")
    if inserto:
        bordes.update(c for t in inserto if 0 < (c := round(t * FPS)) < cuadros)
    ordenados = sorted(bordes)
    return [
        _clip(frase.hablado, f"medios/{archivo}", b - a,
              {"frase": frase.id, "cortes_origen": meta["trozos"], "mapache": meta.get("mapache"),
               "momento_imprescindible": meta.get("ancla")},
              inicio=a, total=cuadros)
        for a, b in zip(ordenados, ordenados[1:])
    ]


def _pista(nombre, clase, clips):
    return _tipo("Track.1", name=nombre, kind=clase, children=clips, source_range=None,
                 metadata={}, effects=[], markers=[])


def _duracion(p, id_):
    meta = p.leer(f"trabajo/frase_{id_:03d}.json", {})
    if not meta.get("sha256"):
        raise ValueError("Reanuda el proyecto para actualizar el montaje antes de exportar la línea de tiempo.")
    return meta, round(meta["dur"] * FPS)


def _tiempo_srt(milisegundos):
    segundos, ms = divmod(milisegundos, 1000)
    minutos, s = divmod(segundos, 60)
    horas, m = divmod(minutos, 60)
    return f"{horas:02d}:{m:02d}:{s:02d},{ms:03d}"


def exportar(p, avisar, parar, *, extras=None):
    titulo, frases = cargar(p.dir / "guion.json")
    final = p.dir / "resumen.mp4"
    if not frases or not final.is_file():
        raise ValueError("Termina el montaje antes de exportar el proyecto editable.")
    archivos.verificar_av(final)
    carpeta_edicion = extras["salida"] if extras else p.dir
    carpeta_edicion.mkdir(exist_ok=True)
    wav = carpeta_edicion / "voz-definitiva.wav"
    srt = carpeta_edicion / "subtitulos.srt"
    destino = carpeta_edicion / "linea-de-tiempo.zip"
    with TemporaryDirectory(dir=p.dir) as tmp:
        raiz = Path(tmp)
        medios = raiz / "medios"
        medios.mkdir()
        imagenes, pistas_voz, subtitulos = [], [], []
        cuadros_total = 0
        for i, frase in enumerate(frases):
            parar()
            meta, cuadros = _duracion(p, frase.id)
            pieza = p.dir / f"trabajo/frase_{frase.id:03d}.mp4"
            if archivos.huella(pieza) != meta["sha256"]:
                raise ValueError(f"La imagen de la frase {frase.id} cambió. Reanuda el montaje.")
            archivo = f"frase-{i + 1:04}.mp4"
            sonido = raiz / f"voz-{i + 1:04}.wav"
            voz = p.dir / f"voz/{frase.id:03d}.wav"
            if archivos.huella(voz) != meta["firma"]["voz"]:
                raise ValueError(f"La voz de la frase {frase.id} cambió. Reanuda el montaje.")
            if meta["firma"].get("texto") != frase.texto or meta["firma"].get("ancla") != frase.ancla:
                raise ValueError(f"La frase {frase.id} cambió. Reanuda el montaje.")
            muestras = round(cuadros * MUESTRAS / FPS)
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(pieza), "-map", "0:v:0",
                            "-c:v", "copy", "-an", str(medios / archivo)], check=True, capture_output=True)
            fuente_locucion = voz
            if extras and not extras.get("pistas"):
                tratamiento = meta["firma"].get("voz_final")
                fuente_locucion = montaje._audio_frase(frase, voz, cuadros * (44100 // FPS), raiz, None, [],
                                                       voz_final=tratamiento)
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(fuente_locucion), "-map", "0:a:0",
                            "-af", f"aresample={MUESTRAS},apad=whole_len={muestras},atrim=end_sample={muestras}",
                            "-ac", "1", "-c:a", "pcm_s16le", str(sonido)], check=True, capture_output=True)
            imagenes.extend(_planos_editables(frase, archivo, meta, cuadros))
            pistas_voz.append((sonido, muestras))
            if frase.hablado:
                dur_voz = meta.get("dur_voz")
                if dur_voz is None:
                    dur_voz = archivos.duracion_pista(archivos.medios(voz), "audio")
                inicio = round(cuadros_total * 1000 / FPS)
                fin = round((cuadros_total / FPS + min(dur_voz, cuadros / FPS)) * 1000)
                if fin > inicio:
                    subtitulos.append(f"{len(subtitulos) + 1}\n{_tiempo_srt(inicio)} --> {_tiempo_srt(fin)}\n{frase.hablado}\n")
            cuadros_total += cuadros
            avisar("Preparando clips editables y voz…", (i + 1) / len(frases) * 80)
        locucion = medios / wav.name
        cuatro = extras.get("pistas") if extras else None
        if cuatro:
            shutil.copyfile(cuatro["voz"], locucion)
        else:
            archivos.concatenar_pcm(pistas_voz, locucion, frecuencia=MUESTRAS, canales=1, parar=parar)
        if montaje_cuadros(final) != cuadros_total:
            raise ValueError("El MP4 y la línea editable no contienen la misma cantidad de cuadros. Reanuda el montaje.")
        if abs(archivos.duracion_pista(archivos.medios(locucion), "audio") - cuadros_total / FPS) > 0.03:
            raise ValueError("El WAV editable no cubre la línea de tiempo completa.")
        archivos.decodificar(locucion, "0:a:0")
        audio = _clip("Voz definitiva", f"medios/{wav.name}", cuadros_total, {})
        tracks = [_pista("Voz", "Audio", [audio])]
        if cuatro:
            for clave, nombre in (("original", "Audio original"), ("ambiente", "Ambiente"), ("musica", "Música")):
                parar()
                pista = medios / (clave + ".wav")
                shutil.copyfile(cuatro[clave], pista)
                tracks.append(_pista(nombre, "Audio", [_clip(nombre, f"medios/{pista.name}", cuadros_total, {})]))
        tracks.append(_pista("Imagen", "Video", imagenes))
        if extras:
            for posicion in ("arriba", "abajo"):
                clips, ultimo = [], 0
                graficos = sorted((x for x in extras["capas"] if x["posicion"] == posicion),
                                  key=lambda x: x["cuadro_inicio"])
                for g in graficos:
                    parar()
                    a, b = g["cuadro_inicio"], g["cuadro_fin"]
                    if a > ultimo:
                        clips.append(_tipo("Gap.1", name="", source_range=_rango(0, a-ultimo),
                                           metadata={}, effects=[], markers=[]))
                    grafico = medios / g["archivo"].name
                    shutil.copyfile(g["archivo"], grafico)
                    clips.append(_clip(g["texto"], f"medios/{grafico.name}", b-a, {"tipo": g["tipo"]}))
                    ultimo = b
                if clips:
                    tracks.append(_pista(f"Gráficos {posicion}", "Video", clips))
        pistas = _tipo("Stack.1", name="Pistas", children=tracks, source_range=None, metadata={}, effects=[], markers=[])
        proyecto = _tipo("Timeline.1", name=titulo or "Resumen Editor", tracks=pistas, metadata={},
                         global_start_time=None)
        otio = raiz / "montaje.otio"
        otio.write_text(json.dumps(proyecto, ensure_ascii=False, indent=1), encoding="utf-8")
        texto_srt = "\n".join(subtitulos)
        (raiz / srt.name).write_text(texto_srt, encoding="utf-8")
        if extras:
            render = medios / "imagen-con-graficos.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(extras["mp4"]), "-map", "0:v:0",
                            "-c:v", "copy", "-an", str(render)], check=True, capture_output=True)
            if montaje_cuadros(render) != cuadros_total:
                raise ValueError("La imagen con gráficos no conserva todos los cuadros de la edición.")
            imagen_nativa, inicio = [], 0
            for clip in imagenes:
                n = clip["source_range"]["duration"]["value"]
                imagen_nativa.append(_clip(clip["name"], f"medios/{render.name}", n, clip["metadata"],
                                           inicio=inicio, total=cuadros_total))
                inicio += n
            # Kdenlive conserva los cortes de la línea y muestra el gráfico ya compuesto.
            # El OTIO y los ASS mantienen cada tarjeta aparte.
            audio_nativo = [t for t in tracks if t["kind"] == "Audio"]
            kdenlive.escribir(raiz / "montaje.kdenlive", [*audio_nativo, _pista("Imagen", "Video", imagen_nativa)],
                              extras["tamano"], FPS, cuadros_total)
            shutil.copyfile(extras["ass"], raiz / "graficos.ass")
            archivos.guardar_json(raiz / "graficos.json", extras["mapa"])
        with archivos.temporal(destino) as zip_temporal:
            with ZipFile(zip_temporal, "w", compression=ZIP_STORED) as archivo:
                graficos = [raiz / "montaje.kdenlive", raiz / "graficos.ass", raiz / "graficos.json"] if extras else []
                for ruta in [otio, raiz / srt.name, *graficos, *sorted(medios.iterdir())]:
                    parar()
                    archivo.write(ruta, ruta.relative_to(raiz).as_posix())
            parar()
            with archivos.temporal(wav) as wav_temporal, archivos.temporal(srt) as srt_temporal:
                shutil.copyfile(locucion, wav_temporal)
                srt_temporal.write_text(texto_srt, encoding="utf-8")
    avisar("Exportación comprobada", 100)
    return [wav, destino, srt] if extras else [final, wav, destino, srt]
