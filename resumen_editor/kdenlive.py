"""Versión nativa de la línea de tiempo portátil, con rutas relativas al proyecto."""
from pathlib import Path
from xml.etree import ElementTree as XML


def _prop(elemento, datos):
    for k, v in datos.items():
        XML.SubElement(elemento, "property", name=k).text = str(v)


def escribir(ruta: Path, pistas, tamano, fps, cuadros):
    w, h = tamano
    raiz = XML.Element("mlt", {"LC_NUMERIC": "C", "producer": "main_bin", "version": "7.0.0"})
    XML.SubElement(raiz, "profile", description="Resumen Editor", width=str(w), height=str(h),
                   frame_rate_num=str(fps), frame_rate_den="1", progressive="1", colorspace="709",
                   sample_aspect_num="1", sample_aspect_den="1", display_aspect_num=str(w), display_aspect_den=str(h))
    medios = {}
    for pista in pistas:
        for clip in pista["children"]:
            if clip["OTIO_SCHEMA"] != "Clip.1":
                continue
            ref = clip["media_reference"]
            archivo = ref["target_url"]
            if archivo in medios:
                continue
            n = len(medios) + 4
            identificador = f"medio{n}"
            dur = round(ref["available_range"]["duration"]["value"])
            imagen = archivo.endswith(".png")
            audio = pista["kind"] == "Audio"
            productor = XML.SubElement(raiz, "producer" if imagen else "chain",
                                       id=identificador, attrib={"in": "0", "out": str(dur-1)})
            _prop(productor, {"resource": archivo, "mlt_service": "qimage" if imagen else "avformat",
                             "length": dur, "eof": "pause", "kdenlive:id": n,
                             "kdenlive:clipname": Path(archivo).stem, "kdenlive:folderid": -1,
                             "set.test_audio": int(not audio), "set.test_image": int(audio)})
            medios[archivo] = identificador, dur
    binario = XML.SubElement(raiz, "playlist", id="main_bin")
    _prop(binario, {"kdenlive:docproperties.version": "1.04", "kdenlive:docproperties.decimalPoint": ".",
                   "kdenlive:docproperties.zoneout": cuadros, "xml_retain": 1})
    if (w, h) in {(1920, 1080), (1280, 720)}:
        _prop(binario, {"kdenlive:docproperties.profile": f"atsc_{h}p_{fps}"})
    for nombre, dur in medios.values():
        XML.SubElement(binario, "entry", producer=nombre, attrib={"in": "0", "out": str(dur-1)})
    fondo = XML.SubElement(raiz, "producer", id="black_track", attrib={"in": "0", "out": str(cuadros-1)})
    _prop(fondo, {"resource": "black", "mlt_service": "color", "length": cuadros, "set.test_audio": 1})
    for n, pista in enumerate(pistas, 1):
        lista = XML.SubElement(raiz, "playlist", id=f"lista{n}")
        audio = pista["kind"] == "Audio"
        if audio:
            _prop(lista, {"kdenlive:audio_track": 1})
        for clip in pista["children"]:
            rango = clip["source_range"]
            dur = round(rango["duration"]["value"])
            if clip["OTIO_SCHEMA"] == "Gap.1":
                XML.SubElement(lista, "blank", length=str(dur))
            else:
                inicio = round(rango["start_time"]["value"])
                id_medio, _ = medios[clip["media_reference"]["target_url"]]
                XML.SubElement(lista, "entry", producer=id_medio,
                               attrib={"in": str(inicio), "out": str(inicio+dur-1)})
        segunda = XML.SubElement(raiz, "playlist", id=f"reserva{n}")
        if audio:
            _prop(segunda, {"kdenlive:audio_track": 1})
        pista_mlt = XML.SubElement(raiz, "tractor", id=f"pista{n}")
        _prop(pista_mlt, {"kdenlive:track_name": pista["name"], "kdenlive:timeline_active": 1,
                         **({"kdenlive:audio_track": 1} if audio else {})})
        for nombre in (f"lista{n}", f"reserva{n}"):
            XML.SubElement(pista_mlt, "track", producer=nombre, hide="video" if audio else "audio")
    montaje = XML.SubElement(raiz, "tractor", id="timeline", attrib={"in": "0", "out": str(cuadros-1)})
    XML.SubElement(montaje, "track", producer="black_track")
    for n in range(1, len(pistas)+1):
        XML.SubElement(montaje, "track", producer=f"pista{n}")
    for n, pista in enumerate(pistas, 1):
        transicion = XML.SubElement(montaje, "transition")
        audio = pista["kind"] == "Audio"
        servicio = "mix" if audio else "composite"
        _prop(transicion, {"a_track": 0, "b_track": n, "mlt_service": servicio, "kdenlive_id": servicio,
                           "always_active": 1, "internal_added": 237,
                           **({"accepts_blanks": 1, "sum": 1} if audio else {})})
    XML.indent(raiz, space=" ")
    XML.ElementTree(raiz).write(ruta, encoding="utf-8", xml_declaration=True)
