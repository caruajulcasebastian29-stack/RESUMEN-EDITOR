"""Prepara una mezcla revisable sobre los cortes ya comprobados del proyecto."""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from . import archivos, editorial, guion, montaje

TASA = 44100
PISTAS = ("voz", "original", "ambiente", "musica")
GANANCIAS = {"original": -10, "ambiente": -16, "musica": -15}
CARPETA = "sonido"


def fuente(p):
    mapa = p.dir / "paquete-labs.json"
    if mapa.is_file():
        return archivos.huella(mapa)
    # El archivo puede ser grande. Se calcula una sola vez por copia del proyecto.
    estado = p.dir / CARPETA / "fuente.json"
    datos = p._registro(f"{CARPETA}/fuente.json")
    st = p.origen.stat()
    identidad = [st.st_size, st.st_mtime_ns, st.st_ctime_ns]
    if datos.get("archivo") != identidad:
        datos = {"archivo": identidad, "huella": archivos.huella(p.origen)}
        archivos.guardar_json(estado, datos)
    return datos["huella"]


def _segundos(t):
    return type(t) in (float, int) and math.isfinite(t) and 0 <= t < 86400


def validar(p, plan):
    if not isinstance(plan, dict) or plan.get("version") != 1 or not isinstance(plan.get("eventos"), list):
        raise ValueError("Se necesita un mapa de sonido con versión 1 y una lista de momentos.")
    if plan.get("huella") != fuente(p):
        raise ValueError("El mapa de sonido corresponde a otra película o a otro mapa de Labs.")
    vistos = set()
    eventos = []
    for i, e in enumerate(plan["eventos"], 1):
        if not isinstance(e, dict):
            raise ValueError(f"Momento {i} · revisa los datos.")
        clave, pista = e.get("id"), e.get("pista")
        inicio, fin, desde = e.get("inicio"), e.get("fin"), e.get("desde", 0)
        estado, motivo = e.get("estado", "por_confirmar"), e.get("motivo", "")
        if (not isinstance(clave, str) or not clave.strip() or clave in vistos
                or pista not in (*GANANCIAS, "pausa") or estado not in ("usar", "omitir", "por_confirmar")
                or not _segundos(inicio) or not _segundos(fin) or fin <= inicio or not _segundos(desde)
                or not isinstance(motivo, str)):
            raise ValueError(f"Momento {i} · revisa el identificador, la pista y los segundos de inicio y fin.")
        vistos.add(clave)
        eventos.append(dict(id=clave, pista=pista, inicio=inicio, fin=fin, motivo=motivo, estado=estado, desde=desde))
    return {"version": 1, "huella": plan["huella"], "eventos": eventos}


def guardar_pista(p, pista, archivo, nombre):
    if pista not in GANANCIAS:
        raise ValueError("Selecciona una pista de sonido válida.")
    with archivos.temporal(p.dir / CARPETA / f"{pista}.audio") as temporal:
        with temporal.open("wb") as salida:
            shutil.copyfileobj(archivo, salida)
        medio = archivos.medios(temporal)
        if any(x.get("codec_type") == "video" and not x.get("disposition", {}).get("attached_pic")
               for x in medio.get("streams", [])):
            raise ValueError("Selecciona un archivo de audio de la misma copia de la película.")
        duracion = archivos.duracion_pista(medio, "audio")
        datos = {"nombre": Path((nombre or pista).replace("\\", "/")).name, "duracion": duracion,
                 "huella": archivos.huella(temporal)}
    p.escribir(f"{CARPETA}/{pista}.json", datos)


def estado(p):
    proyecto_listo = (p.dir / "resumen.mp4").is_file() and not p.estado().get("montaje_pendiente")
    resultado = p.leer(f"{CARPETA}/resultado.json", {})
    plan = p.leer(f"{CARPETA}/mapa.json")
    if plan is None:
        plan = p.leer("entender/sonido-propuesto.json")
    huella = fuente(p) if proyecto_listo else None
    aviso = ""
    if plan and proyecto_listo:
        try:
            plan = validar(p, plan)
        except ValueError as error:
            aviso, plan = str(error), None
    pistas = {k: p.leer(f"{CARPETA}/{k}.json") for k in GANANCIAS}
    marca_video = (p.dir / "resumen.mp4").stat().st_mtime_ns if proyecto_listo else None
    vigente = (resultado.get("marca_video") == marca_video and resultado.get("plan") == plan
               and resultado.get("pistas") == pistas)
    return dict(listo=proyecto_listo, huella=huella, plan=plan, pistas=pistas,
                resultado=resultado, aviso=aviso, vigente=vigente,
                labs=(p.dir / "paquete-labs.json").is_file())


def _ejecutar(args, parar):
    with subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, args)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as proceso:
        try:
            while True:
                parar()
                try:
                    _, error = proceso.communicate(timeout=.25)
                    break
                except subprocess.TimeoutExpired:
                    pass
            if proceso.returncode:
                raise ValueError("FFmpeg no pudo preparar el sonido. " + error.decode(errors="replace")[-450:])
        finally:
            if proceso.poll() is None:
                proceso.kill()
                proceso.communicate()


def _linea(edicion, parar):
    _, frases = guion.cargar(edicion.dir / "guion.json")
    labs = edicion.leer("paquete-labs.json")
    mapa = labs["clips"] if labs else None
    piezas, tramos, reloj = [], [], 0.0
    for f in frases:
        parar()
        meta, cuadros = editorial._duracion(edicion, f.id)
        voz = edicion.dir / f"voz/{f.id:03d}.wav"
        firma = meta["firma"]
        if (not voz.is_file() or firma.get("voz") != archivos.huella(voz) or firma.get("texto") != f.texto
                or firma.get("ancla") != f.ancla):
            raise ValueError(f"Actualiza el montaje de la frase {f.id} antes de mezclar.")
        largo = cuadros / montaje.FPS
        cursor = 0.0
        for inicio, fin in meta["trozos"]:
            fin = min(fin, inicio + largo - cursor)
            if fin <= inicio:
                break
            if mapa:
                for clip in mapa:
                    a, b = max(inicio, clip["inicio"]), min(fin, clip["fin"])
                    if b > a and not clip["congelado"]:
                        tramos.append((clip["pelicula"][0] + a - clip["inicio"],
                                       clip["pelicula"][0] + b - clip["inicio"], reloj + cursor + a - inicio))
            else:
                tramos.append((inicio, fin, reloj + cursor))
            cursor += fin - inicio
        piezas.append((f, voz, cuadros, firma.get("voz_final")))
        reloj += largo
    total = sum(x[2] for x in piezas)
    if not total or montaje._cuadros(edicion.dir / "resumen.mp4") != total:
        raise ValueError("Actualiza el montaje antes de preparar el sonido.")
    return piezas, tramos, total * (TASA // montaje.FPS)


def _ubicar(plan, tramos):
    """Solo usa el metraje que contiene la escena. Junta piezas contiguas de la misma aparición."""
    ubicados, revision = [], []
    for e in plan["eventos"]:
        if e["estado"] == "omitir":
            continue
        partes = []
        for a, b, salida in tramos:
            desde, hasta = max(a, e["inicio"]), min(b, e["fin"])
            if hasta <= desde:
                continue
            t = salida + desde - a
            if (partes and abs(partes[-1][1] - desde) <= 1 / TASA
                    and abs(partes[-1][2] + partes[-1][1] - partes[-1][0] - t) <= 1 / TASA):
                partes[-1][1] = hasta
            else:
                partes.append([desde, hasta, t])
        parte = next((x for x in partes if abs(x[0] - e["inicio"]) <= 1 / TASA
                      and abs(x[1] - e["fin"]) <= 1 / TASA), None)
        if parte is None:
            revision.append(dict(id=e["id"], aviso="El montaje no contiene el momento completo."))
            continue
        inicio = round(parte[2] * TASA)
        fin = inicio + round((e["fin"] - e["inicio"]) * TASA)
        revision.append(dict(id=e["id"], inicio=inicio / TASA, fin=fin / TASA,
                             aviso="Por confirmar." if e["estado"] == "por_confirmar" else ""))
        if e["estado"] == "usar":
            ubicados.append(dict(e, salida=inicio, termina=fin))
    return ubicados, revision


def _recortar(tramos, silencios):
    for a, b in silencios:
        nuevos = []
        for ini, fin, pos in tramos:
            if fin <= a or ini >= b:
                nuevos.append((ini, fin, pos))
                continue
            if ini < a:
                nuevos.append((ini, a, pos))
            if fin > b:
                nuevos.append((b, fin, pos + b - ini))
        tramos = nuevos
    return tramos


def _silencio(wav, muestras, parar):
    while muestras > 0:
        parar()
        n = min(muestras, TASA)
        wav.writeframesraw(bytes(n * 4))
        muestras -= n


def _pista(ruta, archivo, tramos, total, ganancia, parar):
    with archivos.temporal(ruta) as temporal, TemporaryDirectory(dir=ruta.parent) as tmp:
        corte = Path(tmp) / "corte.wav"
        with wave.open(str(temporal), "wb") as wav:
            wav.setparams((2, 2, TASA, 0, "NONE", "not compressed"))
            cursor = 0
            for ini, fin, pos in tramos:
                if not archivo or fin <= ini:
                    continue
                _silencio(wav, ini - cursor, parar)
                longitud = fin - ini
                borde = min(600, longitud // 3)
                filtro = (f"aresample={TASA},volume={ganancia}dB,apad=whole_len={longitud},atrim=end_sample={longitud}"
                          f",afade=t=in:ns={max(1, borde)},afade=t=out:ss={longitud-borde}:ns={max(1, borde)}")
                _ejecutar(["-ss", f"{pos / TASA:.9f}", "-i", archivo, "-map", "0:a:0",
                           "-af", filtro,
                           "-ac", 2, "-c:a", "pcm_s16le", corte], parar)
                with wave.open(str(corte), "rb") as parte:
                    for inicio in range(0, longitud, TASA):
                        parar()
                        n = min(TASA, longitud - inicio)
                        wav.writeframesraw(parte.readframes(n).ljust(n * 4, b"\0"))
                cursor = fin
            _silencio(wav, total - cursor, parar)


def _armar_pistas(p, edicion, ruta, piezas, eventos, total, revision, avisar, parar, plan):
    if not (ruta / "voz.wav").is_file():
        with TemporaryDirectory(dir=ruta) as tmp:
            pistas_voz = []
            for f, voz, cuadros, voz_final in piezas:
                parar()
                n = cuadros * (TASA // montaje.FPS)
                opciones = {"voz_final": voz_final} if voz_final else {}
                limpio = montaje._audio_frase(f, voz, n, Path(tmp), None, [], **opciones)
                pistas_voz.append((limpio, n))
            with archivos.temporal(ruta / "voz.wav") as temporal:
                archivos.concatenar_pcm(pistas_voz, temporal, frecuencia=TASA, canales=2, parar=parar)
    silencios = [(e["salida"], e["termina"]) for e in eventos if e["pista"] == "pausa"]
    for i, (pista, ganancia) in enumerate(GANANCIAS.items(), 1):
        avisar(f"Preparando pista de {pista}…", 35 + i * 12)
        fuente_local = p.dir / CARPETA / f"{pista}.audio"
        archivo = fuente_local if fuente_local.exists() else None
        if pista == "original" and archivo is None and not (edicion.dir / "paquete-labs.json").is_file():
            if any(x.get("codec_type") == "audio" for x in archivos.medios(edicion.origen)["streams"]):
                archivo = edicion.origen
        elegidos = sorted((e for e in eventos if e["pista"] == pista), key=lambda e: e["salida"])
        tramos = []
        dur = archivos.duracion_pista(archivos.medios(archivo), "audio") if archivo and elegidos else None
        for e in elegidos:
            desde = e["inicio"] if pista == "original" else e["desde"]
            inicio, fin = e["salida"], min(e["termina"], total)
            aviso = next(r for r in revision if r["id"] == e["id"])
            if not archivo:
                aviso["aviso"] = "Falta cargar audio para este momento."
            elif tramos and inicio < tramos[-1][1]:
                aviso["aviso"] = "Se cruza con otro momento de esta pista. Ajusta uno de los dos."
            elif dur is not None and desde + (fin - inicio) / TASA > dur + .001:
                aviso["aviso"] = "El archivo de audio no cubre este momento completo."
            elif fin > inicio:
                tramos.append((inicio, fin, round(desde * TASA)))
        if pista != "original" and archivo and not elegidos:
            # Un fondo importado sin momentos se deja sonar desde el comienzo, hasta donde llegue.
            if not any(e["pista"] == pista for e in plan["eventos"]):
                fin = min(total, round(archivos.duracion_pista(archivos.medios(archivo), "audio") * TASA))
                tramos = [(0, fin, 0)]
        if pista != "original":
            tramos = _recortar(tramos, silencios)
        destino = ruta / f"{pista}.wav"
        if not destino.is_file():
            _pista(destino, archivo, tramos, total, ganancia, parar)


def _mezclar(entrada, video, salida, parar):
    argumentos = ["-i", video]
    for pista in PISTAS:
        argumentos += ["-i", entrada / f"{pista}.wav"]
    filtro = ("[1:a]asplit=4[v][c2][c3][c4];"
              "[2:a][c2]sidechaincompress=threshold=0.03:ratio=5:attack=12:release=240[original];"
              "[3:a][c3]sidechaincompress=threshold=0.03:ratio=7:attack=12:release=280[ambiente];"
              "[4:a][c4]sidechaincompress=threshold=0.03:ratio=9:attack=12:release=320[musica];"
              "[v][original][ambiente][musica]amix=inputs=4:normalize=0:duration=first,"
              "aresample=176400,alimiter=limit=0.84:level=0:latency=1,aresample=44100[mezcla]")
    with archivos.temporal(salida) as temporal:
        _ejecutar([*argumentos, "-filter_complex", filtro, "-map", "0:v:0", "-map", "[mezcla]",
                   "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", temporal], parar)
        archivos.verificar_av(temporal)
        parar()


def exportar(p, avisar, parar):
    """Prepara la vista previa, el MP4 y las cuatro pistas sin reemplazar la edición de entrada."""
    cfg = estado(p)
    if not cfg["listo"] or cfg["aviso"]:
        raise ValueError(cfg["aviso"] or "Termina de actualizar el montaje antes de mezclar.")
    plan = cfg["plan"] or {"version": 1, "huella": cfg["huella"], "eventos": []}
    video = p.dir / "resumen.mp4"
    marca_video = video.stat().st_mtime_ns
    firma = {"version": 1, "video": archivos.huella(video), "guion": archivos.huella(p.dir / "guion.json"),
             "plan": plan, "pistas": {k: archivos.huella(ruta) for k in GANANCIAS
                                     if (ruta := p.dir / CARPETA / f"{k}.audio").is_file()}}
    revision_id = hashlib.sha256(json.dumps(firma, sort_keys=True).encode()).hexdigest()[:24]
    salida = p.dir / CARPETA / revision_id
    salida.mkdir(parents=True, exist_ok=True)
    avisar("Ubicando los sonidos sobre el montaje…", 10)
    piezas, tramos, total = _linea(p, parar)
    eventos, revision = _ubicar(plan, tramos)
    checkpoint = salida / "pistas.json"
    if not checkpoint.is_file() or not all((salida / f"{k}.wav").is_file() for k in PISTAS):
        _armar_pistas(p, p, salida, piezas, eventos, total, revision, avisar, parar, plan)
        archivos.guardar_json(checkpoint, revision)
    else:
        revision = json.loads(checkpoint.read_text(encoding="utf-8"))
    avisar("Mezclando la narración con las otras pistas…", 85)
    mp4 = salida / "resumen-con-sonido.mp4"
    _mezclar(salida, video, mp4, parar)
    if (archivos.huella(video) != firma["video"] or archivos.huella(p.dir / "guion.json") != firma["guion"]
            or p.estado().get("montaje_pendiente")):
        raise ValueError("El montaje cambió durante la mezcla. Prepara el sonido otra vez.")
    partes = [mp4, *(salida / f"{k}.wav" for k in PISTAS)]
    p.escribir(f"{CARPETA}/resultado.json", {"archivos": [x.relative_to(p.dir).as_posix() for x in partes],
                                            "momentos": revision, "huella_video": firma["video"],
                                            "marca_video": marca_video, "plan": cfg["plan"], "pistas": cfg["pistas"]})
    return partes
