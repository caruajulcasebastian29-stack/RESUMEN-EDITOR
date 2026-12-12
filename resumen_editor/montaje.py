"""Montaje: ajusta las imágenes del resumen original a la nueva narración del mapache.

Cada frase nueva usa los planos del tramo del video original que cuenta (frase.fuente), sin los tramos
excluidos (autopromoción, pantalla final). Encima van las tarjetas, rótulos, sticker de censura y el
mapache; debajo, la voz nueva y, si existe, la música y los efectos del original sin su narrador.
"""
from __future__ import annotations

import json
import math
import subprocess
import wave
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from PIL import Image

from . import recursos
from .config import estilo
from . import ajuste_cortes, archivos
from .guion import Frase
from .limpieza import filtro_logo

FPS = 30


def duracion_audio(ruta: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def _restar(a: float, b: float, excluidos: list[dict]) -> list[tuple[float, float]]:
    partes = [(a, b)]
    for ex in excluidos:
        nuevas = []
        for s, e in partes:
            if ex["fin"] <= s or ex["inicio"] >= e:
                nuevas.append((s, e))
                continue
            if ex["inicio"] > s:
                nuevas.append((s, ex["inicio"]))
            if ex["fin"] < e:
                nuevas.append((ex["fin"], e))
        partes = nuevas
    return [(s, e) for s, e in partes if e - s > 0.3]


def elegir_planos(fuente: tuple[float, float], dur: float, cortes: list[dict],
                  excluidos: list[dict]) -> list[tuple[float, float]]:
    """Trozos (inicio, fin) del original que suman `dur` segundos, respetando el ritmo de corte.

    Reparte el tiempo entre los planos del tramo de forma pareja (ningún plano pasa de plano_s.max);
    si faltan imágenes, vuelve a usar los planos del tramo, como hacen los canales de referencia.
    """
    cfg = estilo("montaje")["plano_s"]
    a, b = fuente
    planos = []
    for p in cortes:
        s, e = max(p["inicio"], a), min(p["fin"], b)
        if e - s > 0.3:
            planos += _restar(s, e, excluidos)
    if not planos:  # tramo vacío: el plano válido más cercano
        validos = [x for p in cortes for x in _restar(p["inicio"], p["fin"], excluidos)]
        planos = [min(validos, key=lambda x: abs(x[0] - a))]
    largos = [min(e - s, cfg["max"]) for s, e in planos]
    if sum(largos) < dur:  # reciclaje de planos
        vueltas = int(dur // sum(largos)) + 1
        planos, largos = planos * vueltas, largos * vueltas
    n = max(1, round(dur / cfg["mediano"]))
    while len(planos) > n:  # sobran planos: se toman repartidos por todo el tramo
        idx = sorted({round(i * (len(planos) - 1) / (n - 1)) for i in range(n)}) if n > 1 else [len(planos) // 2]
        if sum(largos[i] for i in idx) >= dur:
            planos, largos = [planos[i] for i in idx], [largos[i] for i in idx]
            break
        n += 1  # los elegidos no alcanzan: se toma uno más
    lo, hi = 0.0, max(largos)  # reparto parejo: x_i = min(l_i, c) con suma = dur
    for _ in range(50):
        c = (lo + hi) / 2
        if sum(min(l, c) for l in largos) < dur:
            lo = c
        else:
            hi = c
    trozos = []
    for (s, e), l in zip(planos, largos):
        x = min(l, hi)
        if x >= 0.05:
            ini = s + (min(e - s, l) - x) / 2
            trozos.append((ini, ini + x))
    return trozos


def _render_base(video: Path, trozos, logo, tamano, destino: Path, *, ajustar_cuadros=False) -> None:
    W, H = tamano
    entradas, partes = [], []
    acumulado, vistos = 0.0, 0
    decimales = 6 if ajustar_cuadros else 3
    for s, e in trozos:  # una entrada por trozo con búsqueda rápida
        filtro_plano = f"setpts=PTS-STARTPTS,scale={W}:{H},setsar=1,fps={FPS}"
        if ajustar_cuadros:
            acumulado += (e - s) * FPS
            total = round(acumulado)
            cuenta = total - vistos
            vistos = total
            if not cuenta:
                continue
            filtro_plano += f",tpad=stop_mode=clone:stop=1,trim=end_frame={cuenta}"
        i = len(partes)
        entradas += ["-ss", f"{s:.{decimales}f}", "-t", f"{e - s:.{decimales}f}", "-i", str(video)]
        partes.append(f"[{i}:v]{filtro_plano}[t{i}]")
    etiquetas = "".join(f"[t{i}]" for i in range(len(partes)))
    kx, ky = W / _tam_origen(video)[0], H / _tam_origen(video)[1]
    logo_esc = {k: int(v * (kx if k in ("x", "w") else ky)) for k, v in logo.items() if k in "xywh"} if logo else None
    filtro = ";".join(partes) + f";{etiquetas}concat=n={len(partes)}:v=1:a=0," \
             f"{filtro_logo(logo_esc)},format=yuv420p[v]"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *entradas, "-filter_complex", filtro, "-map", "[v]",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(destino)], check=True)


def _tam_origen(video: Path) -> tuple[int, int]:
    from .limpieza import tamano
    return tamano(video)


def _audio_frase(f: Frase, voz: Path, muestras: int, trabajo: Path, fondo: Path | None, trozos, *, voz_final=None) -> Path:
    """Voz + sonido de corte en la grosería + fondo del original (si se separó) bajo la voz."""
    cfg = estilo("montaje")
    salida = trabajo / f"audio_{f.id:03d}.wav"
    entradas = ["-i", str(voz)]
    cadena = ["[0:a]aresample=44100,aformat=channel_layouts=mono"]
    if f.groseria:
        corte = recursos.sonido_corte(trabajo / "corte.wav")
        if voz_final:
            inicio, fin = voz_final["censura"]
            muestra_ini, muestra_fin = math.floor(inicio * 44100), math.ceil(fin * 44100)
            ini = muestra_ini / 44100
            cadena[0] += f",aeval='if(gte(n,{muestra_ini})*lt(n,{muestra_fin}),0,val(0))'"
        else:
            ini = max(0.0, duracion_audio(voz) - cfg["groseria"]["dur_s"] * 0.8)
            cadena[0] += f",volume=enable='gte(t,{ini:.3f})':volume=0"
        entradas += ["-i", str(corte)]
        ms = int(ini * 1000)
        cadena.append(f"[1:a]adelay={ms}|{ms},aresample=44100,aformat=channel_layouts=mono")
    filtro = ";".join(f"{c}[a{i}]" for i, c in enumerate(cadena))
    filtro += f";{''.join(f'[a{i}]' for i in range(len(cadena)))}amix=inputs={len(cadena)}:normalize=0," \
              f"apad=whole_len={muestras},atrim=end_sample={muestras}[voz]"
    final = "[voz]"
    if fondo is not None:
        k = len(entradas) // 2
        entradas += ["-i", str(fondo)]
        trims = "".join(f"[{k}:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[f{i}];"
                        for i, (s, e) in enumerate(trozos))
        filtro += ";" + trims + "".join(f"[f{i}]" for i in range(len(trozos))) + \
                  f"concat=n={len(trozos)}:v=0:a=1,aformat=channel_layouts=mono," \
                  f"volume={cfg['audio']['fondo_bajo_voz_db']}dB[fo];[voz][fo]amix=inputs=2:normalize=0:duration=first[s]"
        final = "[s]"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *entradas, "-filter_complex", filtro, "-map", final,
                    "-ac", "2", "-ar", "44100", str(salida)], check=True)
    return salida


def _agregar_sonido_original(destino, fondo, desde, pausa):
    ini, fin, cuadros = pausa
    muestras = cuadros * (44100 // FPS)
    with TemporaryDirectory(dir=destino.parent) as carpeta:
        cola = Path(carpeta) / "pausa.wav"
        filtro = f"aresample=44100,atrim=end_sample={muestras},afade=d=0.025,afade=t=out:st={fin-ini-.06:.6f}:d=0.06"
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{desde:.6f}", "-t", f"{fin-ini:.6f}",
                        "-i", str(fondo), "-map", "0:a:0", "-af", filtro, "-ac", "2", "-ar", "44100",
                        "-c:a", "pcm_s16le", str(cola)], check=True)
        with wave.open(str(cola), "rb") as original:
            if original.getnframes() < muestras - 1:
                raise ValueError("La pista limpia no cubre toda la pausa marcada.")
        with wave.open(str(destino), "rb") as locucion:
            n = locucion.getnframes()
        with archivos.temporal(destino) as temporal:
            archivos.concatenar_pcm([(destino, n), (cola, muestras)], temporal, frecuencia=44100, canales=2)


def montar_frase(f: Frase, voz: Path, video: Path, cortes, excluidos, logo, tamano, trabajo: Path,
                 fondo: Path | None = None, elector=None, mapache: bool = False, firma=None, limites=None,
                 voz_final=None, ajuste=None, audio_pausa=None, clips_labs=None) -> Path:
    """Arma una frase. Con `elector` (cerebro.cortes.Elector) las tomas se eligen por contenido;
    sin él se usa el reparto por tiempo antiguo. El mapache solo se pone si `mapache` es True:
    hasta tener la animación real no se muestra (Jhon rechazó la imagen fija)."""
    cfg = estilo("montaje")
    W, H = tamano
    trabajo.mkdir(parents=True, exist_ok=True)
    dur_voz = duracion_audio(voz)
    cuadros = voz_final["cuadros"] if voz_final else round((dur_voz + (1.3 if f.pausa else 0.15)) * FPS)
    dur = cuadros / FPS
    tiempos = None
    if elector and not voz_final and dur_voz > 1.5:
        from .cerebro import tiempos_voz
        tiempos = tiempos_voz.medir(voz, f.hablado, dur_voz)
    metodo = ("Fish Audio alineado" if voz_final else
              "whisper" if tiempos else "segmentos de Piper" if limites else "estimación")
    pausa = None
    cuadros_locucion = cuadros
    if ajuste:
        trozos, pausa = ajuste_cortes.resolver(f, ajuste, dur, excluidos, audio_pausa, FPS,
                                              elector=elector, dur_voz=voz_final["fin_hablado"] if voz_final else dur_voz)
    elif elector is not None:
        fuentes = [tuple(x) for x in getattr(f, "fuentes", None) or [f.fuente]]
        trozos = elector.elegir(fuentes, f.hablado, dur_voz, reservar=not getattr(f, "fuentes", None),
                                tiempos=tiempos or limites, ancla=f.ancla)
    else:
        trozos = elegir_planos(f.fuente, dur, cortes, excluidos)
    base = trabajo / f"base_{f.id:03d}.mp4"
    tramos_imagen = trozos + [(pausa[0], pausa[1])] if pausa else trozos
    opciones_cuadros = {"ajustar_cuadros": True} if f.ancla else {}
    _render_base(video, tramos_imagen, logo, tamano, base, **opciones_cuadros)
    audio = _audio_frase(f, voz, cuadros_locucion * (44100 // FPS), trabajo, fondo, trozos, voz_final=voz_final)
    if pausa:
        desde = ajuste_cortes.segundo_audio(pausa[0], pausa[1], clips_labs)
        _agregar_sonido_original(audio, audio_pausa, desde, pausa)
        cuadros += pausa[2]
        dur = cuadros / FPS

    entradas = []
    faltantes = max(0, cuadros - _cuadros(base))
    filtros = [f"[0:v]tpad=stop_mode=clone:stop={faltantes},trim=end_frame={cuadros}[base]"]
    etiqueta = "[base]"

    def poner(ruta: Path, inicio: float, fin: float, imagen: bool) -> None:
        nonlocal etiqueta
        entradas.extend(["-loop", "1", "-t", f"{dur:.3f}", "-i", str(ruta)] if imagen else ["-i", str(ruta)])
        k = entradas.count("-i")
        filtros.append(f"{etiqueta}[{k}:v]overlay=0:0:enable='between(t,{inicio:.2f},{min(fin, cuadros_locucion / FPS):.2f})'[c{k}]")
        etiqueta = f"[c{k}]"

    if f.censura:
        s = recursos.sticker_censura(int(H * 0.8))
        lienzo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        lienzo.alpha_composite(s, ((W - s.width) // 2, (H - s.height) // 2))
        ruta = trabajo / f"censura_{f.id:03d}.png"
        lienzo.save(ruta)
        poner(ruta, 0, dur, True)
    for texto, tipo in ((f.tarjeta, "tarjeta_tiempo"), (f.lugar, "tarjeta_lugar"), (f.rotulo, "rotulo")):
        if texto:
            ruta = trabajo / f"{tipo}_{f.id:03d}.png"
            recursos.tarjeta(texto, tamano, tipo).save(ruta)
            poner(ruta, 0, cfg[tipo]["duracion_s"], True)
    modo_mapache = None
    aviso_mapache = None
    intervalo_mapache = None
    if f.gesto and mapache:
        # Plano completo del mapache reaccionando, en el remate de la frase (como los canales de
        # referencia: 1 a 3 s). La boca se sincroniza con el trozo de voz que cae en ese plano.
        from . import animacion
        largo = min(dur_voz, 3.0, max(1.2, dur_voz * 0.45))
        ini = max(0.0, dur_voz - largo)
        trozo_voz = trabajo / f"voz_inserto_{f.id:03d}.wav"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(voz), "-ss", f"{ini:.3f}", "-t", f"{largo:.3f}",
                        "-af", f"apad=whole_dur={largo:.3f}", str(trozo_voz)], check=True)
        emocion = "groseria" if f.groseria else ("furioso" if f.rata else (f.gesto or f.emocion))
        plano = bool(f.rata or f.groseria or f.gesto in {"remate", "furioso", "frustrado"})
        dimension = tamano if plano else (max(4, W // 9 * 2), max(4, H // 5 * 2))
        esquina = "0:0" if plano else animacion.esquina_segura(base, ini, dur_voz, tamano, dimension)
        cruza_accion = bool(ajuste and f.ancla and ini < f.ancla["voz"] + f.ancla["fin"] - f.ancla["inicio"]
                            and f.ancla["voz"] < dur_voz)
        if cruza_accion:
            aviso_mapache = "La aparición se omite para mantener visible el momento imprescindible."
        elif esquina is None:
            aviso_mapache = "No se comprobó una esquina libre durante la aparición."
        else:
            referencia = None
            orientacion = "izquierda"
            if not plano:
                referencia = trabajo / f"luz_{f.id:03d}.jpg"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{ini + largo * .4:.3f}",
                                "-i", str(base), "-frames:v", "1", str(referencia)], check=True)
                orientacion = "derecha" if int(esquina.split(":")[0]) < W / 2 else "izquierda"
            modo_mapache = "plano" if plano else "esquina"
            clip = animacion.inserto(trozo_voz, emocion, dimension, trabajo / f"mapache_{f.id:03d}.mov",
                                     modo=modo_mapache, orientacion=orientacion, referencia_luz=referencia)
            entradas.extend(["-itsoffset", f"{ini:.3f}", "-i", str(clip)])
            k = entradas.count("-i")
            filtros.append(f"{etiqueta}[{k}:v]overlay={esquina}:eof_action=pass:enable='between(t,{ini:.3f},{dur_voz:.3f})'[c{k}]")
            etiqueta = f"[c{k}]"
            intervalo_mapache = [ini, dur_voz]

    salida = trabajo / f"frase_{f.id:03d}.mp4"
    n_audio = 1 + entradas.count("-i")
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", str(base), *entradas, "-i", str(audio)]
    cmd += ["-filter_complex", ";".join(filtros), "-map", etiqueta]
    cmd += ["-map", f"{n_audio}:a", "-frames:v", str(cuadros), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-ar", "44100", str(salida)]
    with archivos.temporal(salida) as pendiente:
        subprocess.run([*cmd[:-1], str(pendiente)], check=True)
        archivos.verificar_av(pendiente, dur)
        if _cuadros(pendiente) != cuadros:
            raise ValueError(f"La frase {f.id} no se pudo renderizar con todos sus cuadros.")
    registro = {"dur": dur, "dur_voz": voz_final["fin_hablado"] if voz_final else dur_voz, "trozos": tramos_imagen, "firma": firma, "sha256": archivos.huella(salida),
                "pcm_sha256": archivos.huella(audio),
                "usadas": sorted(elector.usadas) if elector else [], "azar": elector.azar.getstate()[1] if elector else [],
                "mapache": modo_mapache, "aviso_mapache": aviso_mapache, "intervalo_mapache": intervalo_mapache,
                "tiempos_voz": tiempos or limites, "metodo_tiempos": metodo, "ancla": f.ancla}
    if pausa:
        registro["pausa_original"] = {"fuente": list(pausa[:2]), "salida": cuadros_locucion / FPS}
    archivos.guardar_json(trabajo / f"frase_{f.id:03d}.json", registro)
    return salida


def _cuadros(video: Path) -> int:
    return next(int(p.get("nb_frames", 0)) for p in archivos.medios(video)["streams"] if p["codec_type"] == "video")


def unir_resumen(piezas, destino: Path, parar) -> Path:
    """Encadena los cuadros exactos y codifica la voz una sola vez, sin acumular el relleno AAC."""
    if not piezas:
        raise ValueError("El montaje no contiene frases.")
    tasa = 44100
    with TemporaryDirectory(prefix="union-", dir=destino.parent) as temporal:
        carpeta = Path(temporal)
        lista = carpeta / "video.ffconcat"
        audio = carpeta / "audio.wav"
        cuadros = 0
        lineas = []
        pistas_pcm = []
        for archivo, pcm, frames in piezas:
            parar()
            ruta = archivo.resolve().as_posix().replace("'", "'\\''")
            lineas.extend([f"file '{ruta}'\n", f"duration {frames / FPS:.9f}\n"])
            pistas_pcm.append((pcm, frames * tasa // FPS))
            cuadros += frames
        lista.write_text("".join(lineas), encoding="utf-8")
        archivos.concatenar_pcm(pistas_pcm, audio, frecuencia=tasa, canales=2, parar=parar)
        with archivos.temporal(destino) as pendiente:
            cmd = ["ffmpeg", "-v", "error", "-nostdin", "-f", "concat", "-safe", "0", "-i", str(lista),
                   "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
                   "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(pendiente)]
            subprocess.run(cmd, check=True)
            archivos.verificar_av(pendiente, cuadros / FPS)
            if _cuadros(pendiente) != cuadros:
                raise ValueError("La salida no contiene todos los cuadros previstos.")
            archivos.decodificar(pendiente, "0:v:0", "0:a:0")
            parar()
    return destino


def unir(partes: list[Path], destino: Path, *, comprobar=False) -> Path:
    if not partes:
        raise ValueError("El montaje no tiene ninguna frase con imagen y voz.")
    with NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".ffconcat", dir=destino.parent, delete=False) as f:
        lista = Path(f.name)
        for pieza in partes:
            valor = pieza.resolve().as_posix().replace("'", "'\\''")
            f.write(f"file '{valor}'\n")
    try:
        with archivos.temporal(destino) as pendiente:
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
                            "-c", "copy", "-movflags", "+faststart", str(pendiente)], check=True)
            if comprobar:
                archivos.verificar_av(pendiente)
                archivos.decodificar(pendiente, "0:v:0", "0:a:0")
    finally:
        lista.unlink(missing_ok=True)
    return destino
