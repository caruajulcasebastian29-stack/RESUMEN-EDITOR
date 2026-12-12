"""Segunda edición a partir de una grabación del guion aprobado."""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import threading
import wave
from pathlib import Path
from uuid import uuid4

from . import archivos, guion, montaje, proyecto as P
from .turno import turno

ESTADO = "fish.json"
CARPETA = "fish"
TASA = 44100
FORMATOS_AUDIO = {".wav": {"wav"}, ".mp3": {"mp3"}, ".m4a": {"m4a", "mov", "mp4"},
                  ".opus": {"ogg"}}


def disponible():
    from importlib.util import find_spec
    return find_spec("resumen_editor.cerebro.voz_final") is not None


def listo(p):
    return (p.estado().get("paso") == "lotes" and not p.estado().get("montaje_pendiente")
            and (p.dir / "guion.json").is_file() and (p.dir / "resumen.mp4").is_file())


def datos(p):
    e = p.leer(ESTADO, {})
    guion_actual = p.dir / "guion.json"
    edicion = f"{CARPETA}/{e['lista']}" if e.get("lista") else None
    lotes = p.leer(f"{edicion}/lotes.json", []) if edicion else []
    return dict(e, edicion=edicion, lotes=lotes, disponible=disponible(),
                copiar=listo(p), desactualizado=bool(edicion and guion_actual.is_file()
                                                     and e.get("guion_lista") != archivos.huella(guion_actual)))


def copiar(p):
    if p.trabajando or not listo(p):
        raise ValueError("Termina de actualizar el montaje provisional antes de copiar el guion.")
    ruta = p.dir / "guion.json"
    firma = archivos.huella(ruta)
    _, todas = guion.cargar(ruta)
    sin_voz = [str(f.id) for f in todas if not f.hablado.strip()]
    if sin_voz:
        raise ValueError("Revisa los bloques sin texto hablado antes de copiar el guion. " + ", ".join(sin_voz))
    frases = todas
    if not frases:
        raise ValueError("El guion no tiene frases para narrar.")
    if firma != archivos.huella(ruta):
        raise ValueError("Cambió el guion. Vuelve a copiarlo.")
    texto = "\n\n".join(f.hablado for f in frases)
    guia = []
    for f in frases:
        indicaciones = [f"Frase {f.id}", f"emoción {f.emocion}", f"ritmo {f.velocidad}"]
        if f.pausa:
            indicaciones.append("pausa al terminar")
        if f.groseria:
            indicaciones.append("marca en la app el tramo de la grosería para aplicar el sonido de corte")
        guia.append(" · ".join(indicaciones))
    return {"guion": firma, "texto": texto, "guia": "\n".join(guia)}


def _copiar_insumos(p, carpeta, firma):
    if copiar(p)["guion"] != firma:
        raise ValueError("El guion provisional cambió. Cópialo otra vez antes de grabar.")
    for nombre in ("guion.json", "limpieza.json", "paquete-labs.json", "entender/tomas.json",
                   "entender/imagen.json", "entender/diagnostico.json", "ajustes-cortes.json"):
        origen = p.dir / nombre
        if origen.is_file():
            with archivos.temporal(carpeta / ("guion-provisional.json" if nombre == "guion.json" else nombre)) as temporal:
                shutil.copyfile(origen, temporal)
    for nombre in ("origen.mp4", "cortes-mudos.mp4", "fondo.wav", "sonido/original.audio"):
        origen = p.dir / nombre
        if origen.is_file():
            destino = carpeta / nombre
            with archivos.temporal(destino) as temporal:
                try:
                    os.link(origen, temporal)
                except OSError:
                    shutil.copyfile(origen, temporal)
    if archivos.huella(carpeta / "guion-provisional.json") != firma or copiar(p)["guion"] != firma:
        raise ValueError("Cambió el guion mientras se preparaba la grabación. Vuelve a copiarlo.")

    _, frases = guion.cargar(carpeta / "guion-provisional.json")
    duraciones = {}
    for f in frases:
        if f.ancla is None:
            continue
        meta = p._registro(f"trabajo/frase_{f.id:03d}.json")
        dur = meta.get("dur_voz")
        archivo = p.dir / f"voz/{f.id:03d}.wav"
        if (not _tiempo(dur) or not 0 <= f.ancla["voz"] < dur or not archivo.is_file()
                or meta.get("firma", {}).get("ancla") != f.ancla):
            continue
        huella = archivos.huella(archivo)
        if meta["firma"].get("voz") == huella and (not f.ancla_voz or f.ancla_voz == huella):
            duraciones[str(f.id)] = dur
    archivos.guardar_json(carpeta / "duraciones-provisionales.json", duraciones)


def importar(p, archivo, nombre, firma):
    extension = Path(nombre or "").suffix.lower()
    if extension not in FORMATOS_AUDIO:
        raise ValueError("Selecciona un audio WAV, MP3, M4A u Opus.")
    archivo_entrada = "grabacion" + extension
    carpeta = p.dir / CARPETA / uuid4().hex
    e = p.leer(ESTADO, {})
    try:
        _copiar_insumos(p, carpeta, firma)
        with archivos.temporal(carpeta / archivo_entrada) as temporal:
            with temporal.open("wb") as salida:
                shutil.copyfileobj(archivo, salida)
            medio = archivos.medios(temporal)
            formatos = set(medio.get("format", {}).get("format_name", "").split(","))
            if not formatos & FORMATOS_AUDIO[extension] or any(
                    x.get("codec_type") == "video" and not x.get("disposition", {}).get("attached_pic")
                    for x in medio.get("streams", [])):
                raise ValueError("El archivo no coincide con el formato de audio seleccionado.")
            archivos.duracion_pista(medio, "audio")
        p.escribir(ESTADO, dict(e, pendiente=carpeta.name, guion=firma, estado="en_pausa",
                               mensaje="Grabación guardada.", archivo_entrada=archivo_entrada, marcas=[]))
    except (OSError, subprocess.SubprocessError) as error:
        shutil.rmtree(carpeta, ignore_errors=True)
        raise ValueError("No se pudo guardar o leer el audio de Fish Audio.") from error
    except BaseException:
        shutil.rmtree(carpeta, ignore_errors=True)
        raise
    if e.get("pendiente"):
        shutil.rmtree(p.dir / CARPETA / e["pendiente"], ignore_errors=True)


def _tiempo(valor):
    return (type(valor) in (int, float) and math.isfinite(valor))


def _validar(frases, filas, duracion):
    if not isinstance(filas, list) or any(not isinstance(f, dict) for f in filas):
        raise ValueError("La medición no devolvió una lista de frases válida.")
    por_id = {}
    for fila in filas:
        numero = fila.get("id")
        if type(numero) is not int or numero in por_id:
            raise ValueError("La medición devolvió una frase repetida o sin número válido.")
        por_id[numero] = fila
    if por_id.keys() - {f.id for f in frases}:
        raise ValueError("La grabación contiene un tramo que no corresponde al guion.")
    errores, tiempos, previo = [], [], 0
    for f in frases:
        fila = por_id.get(f.id, {})
        estado = fila.get("estado", "faltante")
        if estado not in {"alineada", "dudosa", "repetida"}:
            razon = fila.get("motivo") or {"faltante": "falta", "repetida": "se repite",
                                          "dudosa": "coincidencia dudosa"}.get(estado, "medición inválida")
            errores.append(f"Frase {f.id} · {razon}")
            continue
        a, b, limites = fila.get("inicio"), fila.get("fin"), fila.get("limites")
        if (not _tiempo(a) or not _tiempo(b) or not previo <= a < b <= duracion + 0.0005
                or not isinstance(limites, list)
                or any(not _tiempo(t) or not a < t <= b for t in limites)
                or any(t >= s for t, s in zip(limites, limites[1:]))):
            errores.append(f"Frase {f.id} · tiempos o palabras fuera de orden")
            continue
        motivo = fila.get("motivo") or {"dudosa": "Coincidencia dudosa", "repetida": "La frase se repite"}.get(estado)
        avisos = [motivo] if motivo else []
        tiempos.append(dict(fila, fin=min(b, duracion), avisos=avisos))
        previo = b
    if errores:
        raise ValueError("Revisa la grabación antes de montar. " + " / ".join(errores))
    return tiempos


def _preparar_voz(edicion, wav, tiempos, parada):
    """Corta en los huecos del propio WAV y asigna un presupuesto acumulado de cuadros."""
    datos = edicion.leer("guion-provisional.json")
    por_id = {f["id"]: f for f in datos["frases"]}
    muestras_por_cuadro = TASA // montaje.FPS
    carpeta = edicion.dir / "voz"
    carpeta.mkdir(exist_ok=True)
    extras = [x for f in tiempos for x in f.get("extras", [])]
    with wave.open(str(wav), "rb") as audio:
        total = audio.getnframes()
        anterior = None
        for i, fila in enumerate(tiempos):
            parada()
            numero = fila["id"]
            siguiente = tiempos[i + 1] if i + 1 < len(tiempos) else None
            inicio = 0 if anterior is None else round((anterior["fin"] + fila["inicio"]) / 2 * montaje.FPS)
            fin = (math.ceil(total / muestras_por_cuadro) if siguiente is None else
                   round((fila["fin"] + siguiente["inicio"]) / 2 * montaje.FPS))
            antes = anterior["fin"] if anterior else 0
            despues = siguiente["inicio"] if siguiente else total / TASA
            sobra_antes = [b for a, b in extras if antes <= a < b <= fila["inicio"]]
            sobra_despues = [a for a, b in extras if fila["fin"] <= a < b <= despues]
            if sobra_antes:
                propuesta = max(fila.get("corte_antes") or 0, *sobra_antes)
                inicio = max(inicio, math.floor(min(propuesta, fila["inicio"]) * montaje.FPS))
            if sobra_despues:
                propuesta = min(fila.get("corte_despues") or despues, *sobra_despues)
                fin = min(fin, math.ceil(max(propuesta, fila["fin"]) * montaje.FPS))
            inicio *= muestras_por_cuadro
            fin *= muestras_por_cuadro
            if fin <= inicio:
                raise ValueError(f"La frase {numero} no tiene un tramo de voz utilizable.")
            voz = carpeta / f"{numero:03d}.wav"
            audio.setpos(inicio)
            pcm = audio.readframes(min(fin, total) - inicio)
            with archivos.temporal(voz) as temporal:
                with wave.open(str(temporal), "wb") as salida:
                    salida.setparams(audio.getparams())
                    salida.writeframes(pcm)
                    salida.writeframes(b"\0\0" * max(0, fin - total))
            offset = inicio / TASA
            fin_segmento = fin / TASA
            info = {"limites": [t - offset for t in fila["limites"] if offset < t < fin_segmento],
                    "fin_hablado": min(fila["fin"], fin_segmento) - offset,
                    "cuadros": (fin - inicio) // muestras_por_cuadro}
            if censura := fila.get("censura_voz"):
                a, b = censura
                if not offset <= a < b <= fin_segmento:
                    raise ValueError(f"Frase {numero} · el tramo marcado para censura cruza el corte.")
                info["censura"] = [a - offset, b - offset]
            edicion.escribir(f"voz/{numero:03d}.json", info)
            f = dict(por_id[numero])
            if f.get("ancla"):
                if not offset <= fila["ancla_voz"] < fin_segmento:
                    raise ValueError(f"La acción imprescindible de la frase {numero} cae fuera de su tramo de voz.")
                f["ancla"] = dict(f["ancla"], voz=fila["ancla_voz"] - offset)
                f["ancla_voz"] = archivos.huella(voz)
            fila["guion"] = f
            anterior = fila
    edicion.escribir("guion.json", dict(datos, frases=[fila["guion"] for fila in tiempos]))


def _alinear(wav, frases, *, revisar, aviso):
    from .cerebro import modelos, voz_final

    def progreso(mensaje, porcentaje):
        revisar()
        aviso(mensaje, porcentaje)

    rec = voz_final.reconocedor(modelos.ruta("whisper", aviso=progreso))
    resultado = voz_final.alinear(wav, frases, rec=rec, aviso=progreso)
    revisar()
    if resultado["sha256"] != archivos.huella(wav):
        raise ValueError("La grabación cambió durante la medición. Vuelve a importarla.")
    estados = {"ok": "alineada", "falta": "faltante", "revisar": "dudosa"}
    filas = [dict(f, estado=estados[f["estado"]], motivo=" ".join(f["avisos"]),
                  limites=f.get("limites", [])) for f in resultado["frases"]]
    con_duracion = {f["id"] for f in frases if f.get("dur_provisional")}
    for fila in filas:
        if fila["id"] not in con_duracion:
            fila.pop("ancla_sugerida", None)
    for extra in resultado["sobrantes"]:
        con_tiempo = [f for f in filas if _tiempo(f["inicio"]) and _tiempo(f["fin"])]
        if not con_tiempo:
            break
        cercana = min(con_tiempo, key=lambda f: max(f["inicio"] - extra["fin"], extra["inicio"] - f["fin"], 0))
        cercana.setdefault("extras", []).append([extra["inicio"], extra["fin"]])
        cercana["motivo"] = (cercana["motivo"] + " " + f"A los {extra['inicio']:.2f} s: {extra['aviso']}").strip()
    return filas


def _marcas(edicion, frases, filas):
    confirmadas = edicion.leer("marcas.json", {})
    pendientes = []
    for f, fila in zip(frases, filas):
        if not (f.ancla or f.groseria):
            continue
        guardada = confirmadas.get(str(f.id), {})
        ancla = guardada.get("ancla", fila.get("ancla_voz"))
        intervalo = guardada.get("censura", fila.get("censura_voz"))
        a, b = fila["inicio"], fila["fin"]
        ancla_ok = not f.ancla or (_tiempo(ancla) and a <= ancla < b)
        censura_ok = not f.groseria or (isinstance(intervalo, list) and len(intervalo) == 2
                                      and all(_tiempo(t) for t in intervalo) and a <= intervalo[0] < intervalo[1] <= b)
        if not ancla_ok or not censura_ok:
            sugerida = fila.get("ancla_sugerida")
            pendientes.append({"id": f.id, "hablado": f.hablado, "inicio": a, "fin": b,
                              "accion": not ancla_ok,
                              "sugerida": sugerida if _tiempo(sugerida) and a <= sugerida < b else None,
                              "groseria": f.groseria if not censura_ok else None})
        fila["ancla_voz"], fila["censura_voz"] = ancla, intervalo
    return pendientes


def guardar_marcas(p, revision, marcas):
    e = p.leer(ESTADO, {})
    if (not isinstance(marcas, dict) or p.trabajando or not revision
            or e.get("pendiente") != revision or not e.get("marcas")):
        raise ValueError("Actualiza el proyecto para confirmar las marcas de esta grabación.")
    edicion = P.Proyecto(p.dir / CARPETA / revision)
    guardadas = edicion.leer("marcas.json", {})
    for f in e["marcas"]:
        marca = marcas.get(str(f["id"]), {})
        if not isinstance(marca, dict):
            raise ValueError("Revisa los tiempos de las marcas.")
        anterior = dict(guardadas.get(str(f["id"]), {}))
        if f["accion"] and (t := marca.get("ancla")) is not None:
            if not _tiempo(t) or not f["inicio"] <= t < f["fin"]:
                raise ValueError(f"Frase {f['id']} · marca el instante dentro de su tramo de voz.")
            anterior["ancla"] = t
        if f["groseria"] and (rango := marca.get("censura")) is not None:
            if (not isinstance(rango, list) or len(rango) != 2 or not all(_tiempo(t) for t in rango)
                    or not f["inicio"] <= rango[0] < rango[1] <= f["fin"]):
                raise ValueError(f"Frase {f['id']} · marca el inicio y fin de la palabra dentro de su tramo.")
            anterior["censura"] = rango
        guardadas[str(f["id"])] = anterior
    edicion.escribir("marcas.json", guardadas)


def montar(p, estado, avisar, *, alinear=None):
    carpeta = p.dir / CARPETA / estado["pendiente"]
    edicion = P.Proyecto(carpeta)
    edicion._parar = p._parar
    if alinear is None:
        if not disponible():
            raise ValueError("El alineador de Fish Audio aún no está instalado en esta versión.")
        alinear = _alinear
    wav = carpeta / "grabacion-pcm.wav"
    if not wav.is_file():
        avisar("Preparando la grabación…", 0)
        with archivos.temporal(wav) as temporal:
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(carpeta / estado.get("archivo_entrada", "grabacion.wav")),
                            "-map", "0:a:0", "-ac", "1", "-ar", str(TASA), "-c:a", "pcm_s16le", str(temporal)],
                           check=True)
    p.revisar_parada()
    _, frases = guion.cargar(carpeta / "guion-provisional.json")
    with wave.open(str(wav), "rb") as audio:
        dur = audio.getnframes() / TASA
    firma = {"version": 3, "guion": estado["guion"], "wav": archivos.huella(wav)}
    registro = edicion.leer("medicion.json", {})
    if registro.get("firma") != firma:
        duraciones = edicion.leer("duraciones-provisionales.json", {})
        entrada = [dict(id=f.id, hablado=f.hablado, ancla=f.ancla,
                        dur_provisional=duraciones.get(str(f.id))) for f in frases]
        filas = alinear(wav, entrada, revisar=p.revisar_parada, aviso=avisar)
        edicion.escribir("medicion.json", dict(firma=firma, filas=filas))
    else:
        filas = registro["filas"]
    filas = _validar(frases, filas, dur)
    if pendientes := _marcas(edicion, frases, filas):
        p.escribir(ESTADO, dict(estado, estado="confirmar", marcas=pendientes,
                               mensaje="Escucha la grabación y confirma las marcas señaladas."))
        return
    avisar("Reajustando imágenes y sonido a la voz final…", 0)
    _preparar_voz(edicion, wav, filas, p.revisar_parada)
    edicion.montar(voz_externa=True, avance=avisar,
                   avisos_lotes={f["id"]: f["avisos"] for f in filas if f["avisos"]})
    p.revisar_parada()
    anterior = estado.get("lista")
    p.escribir(ESTADO, dict(estado, lista=carpeta.name, guion_lista=estado["guion"], pendiente=None,
                           estado="lista", mensaje="Segunda edición lista para revisar.", progreso=100, marcas=[]))
    if anterior:
        shutil.rmtree(p.dir / CARPETA / anterior, ignore_errors=True)


def iniciar(p):
    e = p.leer(ESTADO, {})
    if p.trabajando or not e.get("pendiente"):
        raise ValueError("Espera el trabajo activo o importa una grabación.")
    p._parar.clear()

    def actualizar(**campos):
        p.escribir(ESTADO, dict(e, **campos))

    def aviso(mensaje, progreso):
        p.revisar_parada()
        actualizar(estado="trabajando", mensaje=mensaje, progreso=progreso)

    def trabajo():
        try:
            with turno(revisar=p.revisar_parada,
                       esperando=lambda: aviso("Esperando turno para analizar la grabación…", 0)):
                montar(p, e, aviso)
        except P.Cancelado:
            actualizar(estado="en_pausa", mensaje="Edición en pausa. Puedes reanudarla.")
        except Exception as error:
            actualizar(estado="error", mensaje=str(error))
        finally:
            p.trabajo_fish = False

    actualizar(estado="trabajando", mensaje="Preparando la segunda edición…", progreso=0)
    p.trabajo_fish = True
    p._hilo = threading.Thread(target=trabajo, daemon=True)
    p._hilo.start()
