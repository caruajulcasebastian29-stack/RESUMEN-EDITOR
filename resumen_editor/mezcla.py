"""Prepara una mezcla revisable sobre los cortes ya comprobados del proyecto."""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np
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
        frase, tipo = e.get("frase_id"), e.get("tipo")
        if (not isinstance(clave, str) or not clave.strip() or clave in vistos
                or pista not in (*GANANCIAS, "pausa") or estado not in ("usar", "omitir", "por_confirmar")
                or not _segundos(inicio) or not _segundos(fin) or fin <= inicio or not _segundos(desde)
                or not isinstance(motivo, str) or (frase is not None and (type(frase) is not int or frase <= 0))
                or (tipo is not None and not isinstance(tipo, str))):
            raise ValueError(f"Momento {i} · revisa el identificador, la pista y los segundos de inicio y fin.")
        vistos.add(clave)
        eventos.append(dict(id=clave, pista=pista, inicio=inicio, fin=fin, motivo=motivo, estado=estado, desde=desde, frase_id=frase, tipo=tipo))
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
    pista_original = _pista_original(p)
    origen = pista_original.stat() if pista_original else None
    marca_original = [str(pista_original.name), origen.st_size, origen.st_mtime_ns] if origen else None
    vigente = (resultado.get("marca_video") == marca_video and resultado.get("plan") == plan
               and resultado.get("pistas") == pistas and resultado.get("marca_original") == marca_original)
    return dict(listo=proyecto_listo, huella=huella, plan=plan, pistas=pistas,
                resultado=resultado, aviso=aviso, vigente=vigente, marca_original=marca_original,
                labs=(p.dir / "paquete-labs.json").is_file())


def _ejecutar(args, parar, *, nivel="error"):
    with subprocess.Popen(["ffmpeg", "-v", nivel, "-nostdin", "-y", *map(str, args)],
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
            return error.decode(errors="replace")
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
                                       clip["pelicula"][0] + b - clip["inicio"], reloj + cursor + a - inicio, f.id))
            else:
                tramos.append((inicio, fin, reloj + cursor, f.id))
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
        for a, b, salida, frase in tramos:
            if e.get("frase_id") is not None and e["frase_id"] != frase:
                continue
            desde, hasta = max(a, e["inicio"]), min(b, e["fin"])
            if hasta <= desde:
                continue
            t = salida + desde - a
            if (partes and abs(partes[-1][1] - desde) <= 1 / TASA
                    and abs(partes[-1][2] + partes[-1][1] - partes[-1][0] - t) <= 1 / TASA):
                partes[-1][1] = hasta
            else:
                partes.append([desde, hasta, t])
        candidatas = [x for x in partes if abs(x[0] - e["inicio"]) <= 1 / TASA]
        if e["pista"] == "original" and len(candidatas) > 1 and e.get("frase_id") is None:
            revision.append(dict(id=e["id"], aviso="El sonido aparece en varios cortes. Indica la frase donde debe oírse."))
            continue
        parte = next((x for x in candidatas if abs(x[1] - e["fin"]) <= 1 / TASA), None)
        if parte is None and e["pista"] == "original":
            parte = next((x for x in candidatas if x[1] - x[0] >= .3), None)
        if parte is None:
            revision.append(dict(id=e["id"], aviso="El montaje no contiene el inicio o un tramo utilizable del momento."))
            continue
        inicio = round(parte[2] * TASA)
        fin = inicio + round((parte[1] - parte[0]) * TASA)
        avisos = []
        if parte[1] < e["fin"] - 1 / TASA:
            avisos.append("Se conserva el inicio del sonido y se recorta al terminar la toma.")
        if e["estado"] == "por_confirmar":
            avisos.append("Por confirmar.")
        revision.append(dict(id=e["id"], inicio=inicio / TASA, fin=fin / TASA, aviso=" ".join(avisos)))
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


def _pista(ruta, archivo, tramos, total, ganancia, pista, silencios, parar):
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
                if pista == "original":
                    entrada, salida = .025, .35
                elif pista == "musica":
                    entrada, salida = .9, .9
                else:
                    entrada, salida = .4, .4
                if any(b == ini for _, b in silencios):
                    entrada = .4
                if any(a == fin for a, _ in silencios):
                    salida = .2
                entra = max(1, min(round(entrada * TASA), longitud // 3))
                sale = max(1, min(round(salida * TASA), longitud // 3))
                filtro = (f"aresample={TASA},volume={ganancia}dB,apad=whole_len={longitud},atrim=end_sample={longitud}"
                          f",afade=t=in:ns={entra},afade=t=out:ss={longitud-sale}:ns={sale}")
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


def _pista_original(p, tipo=None):
    local = p.dir / CARPETA / "original.audio"
    if local.is_file():
        return local
    if tipo == "dialogo" or (p.dir / "paquete-labs.json").is_file():
        return None
    return next((a for ruta in ("fondo.wav", "entender/musica.wav")
                 if (a := p.dir / ruta).is_file()), None)


def _pausa_disponible(ruta, inicio, fin):
    """Comprueba el intervalo real de la locución, incluidos los bordes de la pausa."""
    with wave.open(str(ruta), "rb") as voz:
        a = max(0, inicio - round(.04 * TASA))
        b = min(voz.getnframes(), fin + round(.04 * TASA))
        voz.setpos(a)
        for i in range(a, b, 882):
            datos = np.frombuffer(voz.readframes(min(882, b - i)), dtype="<i2").astype(float)
            if np.sqrt(np.mean(datos ** 2)) > 120:
                return False
    return True


def _bucle(archivo, necesario, tmp, parar):
    """Repite la música con un fundido cruzado antes de recortar los tramos usados."""
    base, salida = Path(tmp) / "musica-base.wav", Path(tmp) / "musica-bucle.wav"
    _ejecutar(["-i", archivo, "-map", "0:a:0", "-ar", TASA, "-ac", 2, "-c:a", "pcm_s16le", base], parar)
    with wave.open(str(base), "rb") as origen, wave.open(str(salida), "wb") as destino:
        total = origen.getnframes()
        if total >= necesario or total < 3:
            return base
        borde = min(round(.8 * TASA), total // 3)
        destino.setparams(origen.getparams())
        curva = np.linspace(0, 1, borde, endpoint=False)[:, None]
        cabeza = np.frombuffer(origen.readframes(borde), dtype="<i2").reshape(-1, 2)
        origen.setpos(total - borde)
        cola = np.frombuffer(origen.readframes(borde), dtype="<i2").reshape(-1, 2)
        cruce = np.rint(cola * (1 - curva) + cabeza * curva).astype("<i2").tobytes()
        escrito, desde = 0, 0
        while escrito < necesario:
            parar()
            origen.setpos(desde)
            largo = min(total - borde - desde, necesario - escrito)
            for i in range(0, largo, TASA):
                parar()
                destino.writeframesraw(origen.readframes(min(TASA, largo - i)))
            escrito += largo
            n = min(borde, necesario - escrito)
            if escrito + borde >= necesario:
                destino.writeframesraw(cola[:n].tobytes())
            else:
                destino.writeframesraw(cruce[:n * 4])
            escrito += n
            desde = borde
    return salida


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
        fuentes = {e["id"]: _pista_original(edicion, e.get("tipo")) for e in eventos if e["pista"] == "original"}
        fuente_local = p.dir / CARPETA / f"{pista}.audio"
        archivo = fuente_local if fuente_local.is_file() else None
        if pista == "original":
            archivo = next((f for f in fuentes.values() if f is not None), None)
        elegidos = sorted((e for e in eventos if e["pista"] == pista), key=lambda e: e["salida"])
        tramos = []
        dur = archivos.duracion_pista(archivos.medios(archivo), "audio") if archivo else None
        for e in elegidos:
            desde = e["inicio"] if pista == "original" else e["desde"]
            inicio, fin = e["salida"], min(e["termina"], total)
            aviso = next(r for r in revision if r["id"] == e["id"])
            if not archivo or (pista == "original" and fuentes[e["id"]] is None):
                aviso["aviso"] = ("Falta una pista limpia de la película para este momento." if pista == "original"
                                  else "Falta cargar audio para este momento.")
            elif pista == "original" and not _pausa_disponible(ruta / "voz.wav", inicio, fin):
                aviso["aviso"] = "La narración ocupa este momento. Hace falta abrir una pausa en el montaje."
            elif tramos and inicio < tramos[-1][1]:
                aviso["aviso"] = "Se cruza con otro momento de esta pista. Ajusta uno de los dos."
            elif dur is not None and (desde >= dur or (pista != "musica" and desde + (fin - inicio) / TASA > dur + .001)):
                aviso["aviso"] = "El archivo de audio no cubre este momento completo."
            elif fin > inicio:
                tramos.append((inicio, fin, round(desde * TASA)))
        if pista != "original" and archivo and not any(e["pista"] == pista for e in plan["eventos"]):
            fin = total if pista == "musica" else min(total, round(dur * TASA))
            tramos = [(0, fin, 0)]
        pausas = [] if pista == "original" else silencios
        tramos = _recortar(tramos, pausas)
        destino = ruta / f"{pista}.wav"
        if not destino.is_file():
            with TemporaryDirectory(dir=ruta) as tmp:
                if pista == "musica" and archivo and tramos:
                    necesario = max(pos + fin - ini for ini, fin, pos in tramos)
                    if necesario > dur * TASA:
                        archivo = _bucle(archivo, necesario, tmp, parar)
                _pista(destino, archivo, tramos, total, ganancia, pista, pausas, parar)


OBJETIVO = "I=-14:TP=-1.5:LRA=11"


def _medir(ruta, parar):
    log = _ejecutar(["-i", ruta, "-map", "0:a:0", "-af", f"loudnorm={OBJETIVO}:print_format=json",
                    "-f", "null", "-"], parar, nivel="info")
    return json.loads(log[log.rfind("{"):log.rfind("}") + 1])


def _mezclar(entrada, video, salida, parar):
    argumentos = []
    for pista in PISTAS:
        argumentos += ["-i", entrada / f"{pista}.wav"]
    filtro = ("[0:a]asplit=3[v][c2][c3];"
              "[2:a][c2]sidechaincompress=threshold=0.03:ratio=7:attack=12:release=280[ambiente];"
              "[3:a][c3]sidechaincompress=threshold=0.03:ratio=9:attack=12:release=320[musica];"
              "[v][1:a][ambiente][musica]amix=inputs=4:normalize=0:duration=first[mezcla]")
    with TemporaryDirectory(dir=salida.parent) as tmp, archivos.temporal(salida) as temporal:
        mezcla = Path(tmp) / "mezcla.wav"
        _ejecutar([*argumentos, "-filter_complex", filtro, "-map", "[mezcla]", "-c:a", "pcm_f32le", mezcla], parar)
        niveles = _medir(mezcla, parar)
        campos = {"I": "input_i", "TP": "input_tp", "LRA": "input_lra", "thresh": "input_thresh"}
        medido = {k: float(niveles[v]) for k, v in campos.items()}
        normalizar = "anull"
        if all(math.isfinite(x) for x in medido.values()):
            valores = ":".join(f"measured_{k}={v}" for k, v in medido.items())
            desfase = float(niveles["target_offset"])
            if math.isfinite(desfase):
                normalizar = f"loudnorm={OBJETIVO}:{valores}:offset={desfase}:linear=true"
        _ejecutar(["-i", video, "-i", mezcla, "-af", normalizar, "-map", "0:v:0", "-map", "1:a:0",
                   "-c:v", "copy", "-c:a", "aac", "-ar", str(TASA), "-b:a", "192k",
                   "-movflags", "+faststart", temporal], parar)
        archivos.verificar_av(temporal, montaje.duracion_audio(video))
        final = _medir(temporal, parar)
        parar()
    return {k: float(final[v]) if math.isfinite(float(final[v])) else None
            for k, v in (("lufs", "input_i"), ("pico_dbtp", "input_tp"))}


def exportar(p, avisar, parar):
    """Prepara la vista previa, el MP4 y las cuatro pistas sin reemplazar la edición de entrada."""
    cfg = estado(p)
    if not cfg["listo"] or cfg["aviso"]:
        raise ValueError(cfg["aviso"] or "Termina de actualizar el montaje antes de mezclar.")
    plan = cfg["plan"] or {"version": 1, "huella": cfg["huella"], "eventos": []}
    video = p.dir / "resumen.mp4"
    marca_video = video.stat().st_mtime_ns
    original = _pista_original(p)
    firma = {"version": 3, "original": archivos.huella(original) if original else None, "video": archivos.huella(video), "guion": archivos.huella(p.dir / "guion.json"),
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
    niveles = _mezclar(salida, video, mp4, parar)
    original_actual = _pista_original(p)
    if (archivos.huella(video) != firma["video"] or archivos.huella(p.dir / "guion.json") != firma["guion"]
            or (archivos.huella(original_actual) if original_actual else None) != firma["original"]
            or p.estado().get("montaje_pendiente")):
        raise ValueError("El montaje cambió durante la mezcla. Prepara el sonido otra vez.")
    partes = [mp4, *(salida / f"{k}.wav" for k in PISTAS)]
    p.escribir(f"{CARPETA}/resultado.json", {"archivos": [x.relative_to(p.dir).as_posix() for x in partes],
                                            "momentos": revision, "niveles": niveles, "huella_video": firma["video"],
                                            "marca_video": marca_video, "plan": cfg["plan"], "pistas": cfg["pistas"],
                                            "marca_original": cfg["marca_original"]})
    return partes
