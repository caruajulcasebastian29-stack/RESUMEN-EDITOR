"""Tarjetas temporizadas sobre el montaje y su exportación portátil."""
from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from . import archivos, editorial, guion, montaje

FPS = montaje.FPS
CARPETA = "acabado"
TIPOS = {"titulo", "personaje", "tiempo", "lugar"}
PISTAS = ("voz", "original", "ambiente", "musica")


def _segundo(t):
    return type(t) in (int, float) and math.isfinite(t) and 0 <= t < 86400


def validar(p, mapa):
    ruta = p.dir / "guion.json"
    if (not ruta.is_file() or not isinstance(mapa, dict) or mapa.get("version") != 1
            or not isinstance(mapa.get("graficos"), list)):
        raise ValueError("Se necesita un guion guardado y un mapa de gráficos de versión 1.")
    if mapa.get("huella_guion") != archivos.huella(ruta):
        raise ValueError("Los gráficos corresponden a otra revisión del guion.")
    _, frases = guion.cargar(ruta)
    ids = {f.id for f in frases}
    usadas, graficos = set(), []
    for n, item in enumerate(mapa["graficos"], 1):
        if not isinstance(item, dict):
            raise ValueError(f"Gráfico {n} · revisa los datos.")
        clave, f, tipo, texto = (item.get(k) for k in ("id", "frase_id", "tipo", "texto"))
        a, b = item.get("inicio"), item.get("fin")
        estado, posicion = item.get("estado", "por_confirmar"), item.get("posicion", "abajo")
        if (not isinstance(clave, str) or not clave.strip() or clave in usadas or len(clave) > 100
                or type(f) is not int or f not in ids
                or not isinstance(tipo, str) or tipo not in TIPOS or not isinstance(texto, str)
                or not texto.strip() or len(texto) > 110
                or not _segundo(a) or not _segundo(b) or b <= a
                or estado not in ("por_confirmar", "usar", "omitir") or posicion not in ("arriba", "abajo")):
            raise ValueError(f"Gráfico {n} · revisa la frase, el texto y sus segundos.")
        usadas.add(clave)
        graficos.append(dict(id=clave, frase_id=f, tipo=tipo, texto=" ".join(texto.split()), inicio=a, fin=b,
                             estado=estado, posicion=posicion, motivo=str(item.get("motivo") or "")[:500]))
    return {"version": 1, "huella_guion": mapa["huella_guion"], "graficos": graficos}


def _estado_mapa(p):
    huella = archivos.huella(p.dir / "guion.json")
    defecto = {"version": 1, "huella_guion": huella, "graficos": []}
    mapa = p.leer(f"{CARPETA}/mapa.json")
    if mapa is None:
        mapa = p.leer("entender/graficos-propuestos.json")
    try:
        return validar(p, mapa) if mapa is not None else defecto, ""
    except ValueError as error:
        return defecto, str(error)


def estado(p):
    if p.estado().get("montaje_pendiente") or not (p.dir / "resumen.mp4").is_file():
        return {"listo": False}
    mapa, aviso = _estado_mapa(p)
    marca = (p.dir / "resumen.mp4").stat().st_mtime_ns
    vista = p._registro(f"{CARPETA}/vista.json")
    if vista.get("marca_video") != marca or vista.get("mapa") != mapa:
        vista = {}
    entrega = p._registro(f"{CARPETA}/entrega.json")
    vigente = entrega.get("marca_video") == marca and entrega.get("mapa") == mapa
    return dict(listo=True, mapa=mapa, aviso=aviso, vista=vista, entrega=entrega, vigente=vigente)


def _linea(p, mapa, parar):
    _, frases = guion.cargar(p.dir / "guion.json")
    tiras, total = {}, 0
    for f in frases:
        parar()
        meta, cuadros = editorial._duracion(p, f.id)
        tiras[f.id] = (total, cuadros, f, meta)
        total += cuadros
    graficos, avisos = [], []
    for e in mapa["graficos"]:
        if e["estado"] == "omitir":
            continue
        t, largo, f, meta = tiras[e["frase_id"]]
        a = math.ceil(e["inicio"] * FPS - 1e-8)
        b = math.floor(e["fin"] * FPS + 1e-8)
        ancla = f.ancla
        detalle = ""
        if a >= b or b > largo:
            detalle = "El gráfico queda fuera de la duración actual de la frase."
        elif ancla and a / FPS < ancla["voz"] + ancla["fin"] - ancla["inicio"] and b / FPS > ancla["voz"]:
            detalle = "El gráfico taparía la acción protegida. Muévelo a otro instante de la frase."
        elif any((f.tarjeta, f.lugar, f.rotulo)) and a / FPS < min(largo / FPS, 2):
            detalle = "Ya hay una tarjeta del guion al principio de esta frase."
        if not detalle:
            graficos.append(dict(e, cuadro_inicio=t + a, cuadro_fin=t + b))
        else:
            avisos.append({"id": e["id"], "detalle": detalle})
    return graficos, avisos, total


def _tiempo(cuadro):
    cs = cuadro * 100 // FPS
    min_, c = divmod(cs, 6000)
    h, mm = divmod(min_, 60)
    ss, cent = divmod(c, 100)
    return f"{h}:{mm:02d}:{ss:02d}.{cent:02d}"


def _ass(graficos, tamano, *, origen=0):
    w, h = tamano
    tam_letra = max(12, round(min(h * .063, w * .042)))
    margen = max(10, round(min(w, h) * .065))
    lineas = [
        "[Script Info]", "ScriptType: v4.00+", "WrapStyle: 0", f"PlayResX: {w}", f"PlayResY: {h}", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
    ]
    for tipo in sorted(TIPOS):
        for pos, alineacion in (("arriba", 8), ("abajo", 2)):
            letra = round(tam_letra * 1.2) if tipo == "titulo" else tam_letra
            color = "&H0000D7FF" if tipo in {"titulo", "tiempo"} else "&H00FFFFFF"
            lineas.append(f"Style: {tipo}-{pos},Arial,{letra},{color},&H00FFFFFF,&H40171924,&H40171924,"
                          f"-1,0,0,0,100,100,0,0,3,3,0,{alineacion},{margen},{margen},{margen},1")
    lineas += ["", "[Events]",
               "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for g in graficos:
        a, b = max(0, g["cuadro_inicio"] - origen), g["cuadro_fin"] - origen
        if b <= a:
            continue
        texto = g["texto"].translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝"}))
        lineas.append(f"Dialogue: 0,{_tiempo(a)},{_tiempo(b)},{g['tipo']}-{g['posicion']},,0,0,0,,{texto}")
    return "\n".join(lineas) + "\n"


def _ffmpeg(args, cwd, parar):
    with subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, args)], cwd=cwd,
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as proc:
        try:
            while True:
                parar()
                try:
                    _, error = proc.communicate(timeout=.25)
                    break
                except subprocess.TimeoutExpired:
                    pass
            if proc.returncode:
                raise ValueError("No se pudo preparar el gráfico. " + error.decode(errors="replace")[-450:])
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()


def _tamano(video):
    v = next(x for x in archivos.medios(video)["streams"] if x["codec_type"] == "video")
    return v["width"], v["height"]


def _render(video, audio, ass, salida, parar, *, origen=0, cuadros, recorte=False):
    with TemporaryDirectory(dir=salida.parent) as carpeta, archivos.temporal(salida) as temporal:
        tmp = Path(carpeta)
        (tmp / "graficos.ass").write_text(ass, encoding="utf-8")
        entradas = ["-i", video.resolve()]
        if audio != video:
            entradas += ["-i", audio.resolve()]
        mapa_audio = "1:a:0" if audio != video else "0:a:0"
        imagen = f"trim=start_frame={origen}:end_frame={origen+cuadros},setpts=N/({FPS}*TB),ass=graficos.ass"
        voz = (["-af", f"atrim=start={origen/FPS:.9f}:end={(origen+cuadros)/FPS:.9f},asetpts=PTS-STARTPTS",
                "-c:a", "aac"] if recorte else ["-c:a", "copy"])
        _ffmpeg([*entradas, "-map", "0:v:0", "-map", mapa_audio, "-vf", imagen, "-r", FPS,
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "18",
                 *voz, "-movflags", "+faststart", temporal.resolve()], tmp, parar)
        archivos.verificar_av(temporal, cuadros / FPS)
        if montaje._cuadros(temporal) != cuadros:
            raise ValueError(f"La vista tiene {montaje._cuadros(temporal)} cuadros y se esperaban {cuadros}.")


def vista(p, clave, avisar, parar):
    mapa, error = _estado_mapa(p)
    if error:
        raise ValueError(error)
    graficos, avisos, total = _linea(p, mapa, parar)
    g = next((x for x in graficos if x["id"] == clave), None)
    if not g:
        raise ValueError(next((x["detalle"] for x in avisos if x["id"] == clave), "Ese gráfico ya no está activo."))
    video = p.dir / "resumen.mp4"
    origen, fin = max(0, g["cuadro_inicio"] - FPS), min(total, g["cuadro_fin"] + FPS)
    salida = p.dir / CARPETA / "vista.mp4"
    salida.parent.mkdir(exist_ok=True)
    avisar("Preparando la vista de este gráfico…", 20)
    _render(video, video, _ass([g], _tamano(video), origen=origen), salida, parar, origen=origen, cuadros=fin-origen, recorte=True)
    p.escribir(f"{CARPETA}/vista.json", dict(id=clave, archivo=salida.relative_to(p.dir).as_posix(), mapa=mapa,
                                          marca_video=video.stat().st_mtime_ns, revision=salida.stat().st_mtime_ns))
    return [salida]


def _mezcla_vigente(p, video, cuadros):
    registro = p.dir / "sonido/resultado.json"
    datos = p._registro("sonido/resultado.json")
    if not datos:
        return None
    plan = p.dir / "sonido/mapa.json"
    if not plan.is_file():
        plan = p.dir / "entender/sonido-propuesto.json"
    insumos = [plan, *(p.dir / "sonido" / f"{k}.audio" for k in PISTAS if k != "voz")]
    if not insumos[1].is_file() and not (p.dir / "paquete-labs.json").is_file():
        insumos += [p.dir / "fondo.wav", p.dir / "entender/musica.wav"]
    if any(x.is_file() and x.stat().st_mtime_ns > registro.stat().st_mtime_ns for x in insumos):
        return None
    if datos.get("huella_video") != archivos.huella(video):
        return None
    if datos.get("marca_video") is not None and datos["marca_video"] != video.stat().st_mtime_ns:
        return None
    archivos_mezcla = datos.get("archivos") or []
    if len(archivos_mezcla) != 5:
        return None
    base = p.dir.resolve()
    rutas = [(base / archivo).resolve() for archivo in archivos_mezcla]
    if any(base not in x.parents or not x.is_file() for x in rutas):
        return None
    mp4, *pistas = rutas
    dur = cuadros / FPS
    if (montaje._cuadros(mp4) != cuadros or any(
            abs(archivos.duracion_pista(archivos.medios(x), "audio") - dur) > 1 / FPS for x in pistas)):
        return None
    if [x.stem for x in pistas] != list(PISTAS):
        return None
    return mp4, dict(zip(PISTAS, pistas))


def exportar(p, avisar, parar):
    mapa, error = _estado_mapa(p)
    if error:
        raise ValueError(error)
    graficos, avisos, cuadros = _linea(p, mapa, parar)
    activos = [g for g in graficos if g["estado"] == "usar"]
    for g in mapa["graficos"]:
        if g["estado"] == "usar" and any(x["id"] == g["id"] for x in avisos):
            raise ValueError("Hay gráficos activos que requieren revisión. Usa su vista previa para comprobar el motivo.")
    por_posicion = {}
    for g in sorted(activos, key=lambda x: x["cuadro_inicio"]):
        pos = g["posicion"]
        if g["cuadro_inicio"] < por_posicion.get(pos, 0):
            raise ValueError("Dos gráficos coinciden en la misma posición. Ajusta sus tiempos o su posición.")
        por_posicion[pos] = g["cuadro_fin"]
    video = p.dir / "resumen.mp4"
    firma_video = archivos.huella(video)
    marca_video = video.stat().st_mtime_ns
    mezcla = _mezcla_vigente(p, video, cuadros)
    audio, pistas = mezcla if mezcla else (video, None)
    raiz = p.dir / CARPETA
    raiz.mkdir(exist_ok=True)
    tamano = _tamano(video)
    texto = _ass(activos, tamano)
    avisar("Renderizando los gráficos aprobados…", 15)
    with TemporaryDirectory(dir=raiz) as tmp:
        trabajo = Path(tmp)
        mp4, ass = trabajo / "resumen-final.mp4", trabajo / "graficos.ass"
        ass.write_text(texto, encoding="utf-8")
        _render(video, audio, texto, mp4, parar, cuadros=cuadros)
        capas = _capas(activos, tamano, trabajo, parar)
        avisar("Preparando la línea de tiempo editable…", 55)
        archivos_edicion = editorial.exportar(
            p, lambda texto, progreso: avisar(texto, 55 + progreso * .4), parar,
            extras={"salida": trabajo, "tamano": tamano, "mp4": mp4, "ass": ass, "capas": capas, "pistas": pistas, "mapa": mapa})
        parar()
        if archivos.huella(video) != firma_video or _estado_mapa(p)[0] != mapa or p.estado().get("montaje_pendiente"):
            raise ValueError("El proyecto cambió. Repite la exportación con la edición actual.")
        carpeta = raiz / uuid4().hex
        carpeta.mkdir()
        destino = [carpeta / x.name for x in [mp4, *archivos_edicion]]
        try:
            for origen, salida in zip([mp4, *archivos_edicion], destino):
                origen.replace(salida)
            p.escribir(f"{CARPETA}/entrega.json", dict(pistas=4 if pistas else 1, avisos=avisos, mapa=mapa,
                                                      marca_video=marca_video,
                                                      archivos=[x.relative_to(p.dir).as_posix() for x in destino]))
        except BaseException:
            shutil.rmtree(carpeta, ignore_errors=True)
            raise
    return destino


def _capas(graficos, tamano, carpeta, parar):
    w, h = tamano
    capas = []
    for i, g in enumerate(graficos, 1):
        ass = _ass([g], tamano, origen=g["cuadro_inicio"])
        (carpeta / "capa.ass").write_text(ass, encoding="utf-8")
        png = carpeta / f"grafico-{i:03d}.png"
        _ffmpeg(["-f", "lavfi", "-i", f"color=c=black@0.0:s={w}x{h}:r=30,format=rgba",
                 "-vf", "ass=capa.ass:alpha=1", "-frames:v", "1", "-c:v", "png", png.resolve()], carpeta, parar)
        capas.append(dict(g, archivo=png))
    return capas
