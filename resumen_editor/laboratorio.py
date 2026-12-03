"""Importa el plan a 30 fps de Resumen Labs y conserva sus tres relojes."""
from __future__ import annotations

import json
import math
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np

from . import archivos

FPS_LABS = 30


def comprobar_voz(mp4: Path, wav: Path, duracion: float) -> None:
    """Compara ventanas de audio sin exigir que PCM y AAC tengan los mismos bytes."""
    tasa = 8000
    ventana = min(1.6, duracion / 4)
    margen = round(tasa * 0.045)

    def leer(ruta, desde):
        salida = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", str(desde), "-i", str(ruta),
                                "-map", "0:a:0", "-t", str(ventana), "-ac", "1", "-ar", str(tasa),
                                "-f", "f32le", "-"], capture_output=True, check=True)
        return np.frombuffer(salida.stdout, dtype="<f4")

    comparadas = 0
    for fraccion in (0.18, 0.42, 0.68, 0.85):
        desde = min(duracion - ventana, duracion * fraccion)
        a, b = leer(mp4, desde), leer(wav, desde)
        n = min(len(a), len(b))
        if n <= 2 * margen:
            continue
        a, b = a[:n], b[:n]
        central = b[margen:-margen].copy()
        central -= central.mean()
        if np.linalg.norm(central) < 1e-3:
            continue
        a = a - a.mean()
        correlacion = np.correlate(a, central, mode="valid")
        mejor = int(np.argmax(correlacion))
        escala = np.linalg.norm(a[mejor:mejor + len(central)]) * np.linalg.norm(central)
        if escala <= 0 or float(correlacion[mejor] / escala) < 0.70:
            raise ValueError(f"El WAV provisional no coincide con el audio del MP4 en {desde:.1f} s.")
        comparadas += 1
    if not comparadas:
        raise ValueError("No se encontró una ventana con voz para comprobar el WAV provisional.")


def comprobar_cortes(mp4: Path, cortes: Path, duracion: float) -> None:
    filtro = "crop=iw:ih*0.72:0:0,scale=64:36,format=gray"

    def ver(ruta, segundos):
        r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", str(segundos), "-i", str(ruta),
                            "-map", "0:v:0", "-frames:v", "1", "-vf", filtro, "-f", "rawvideo", "-"],
                           capture_output=True, check=True)
        return np.frombuffer(r.stdout, dtype=np.uint8).astype(np.float32)

    errores = []
    for fraccion in (0.15, 0.35, 0.60, 0.85):
        a, b = ver(mp4, fraccion * duracion), ver(cortes, fraccion * duracion)
        if a.size != 64 * 36 or b.size != a.size:
            raise ValueError("No se pudieron leer los fotogramas de los cortes mudos.")
        errores.append(float(np.mean(np.abs(a - b))) / 255)
    if sum(x < 0.10 for x in errores) < 3:
        raise ValueError("Los cortes mudos no coinciden con la imagen del resumen.")


def _numero(valor) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (float, int)) or not math.isfinite(valor):
        raise ValueError("El mapa de Labs contiene un tiempo inválido.")
    return float(valor)


def plano(mapa: dict, duracion: float) -> dict:
    if not isinstance(mapa, dict):
        raise ValueError("El mapa de Labs debe ser un objeto JSON.")
    plan = mapa.get("plan", mapa)
    if not isinstance(plan, dict) or plan.get("version") != 1 or not isinstance(plan.get("clips"), list):
        raise ValueError("El JSON debe contener un plan de montaje v1 de Resumen Labs.")
    resultado = mapa.get("result")
    if resultado is not None:
        if (not isinstance(resultado, dict) or not plan.get("revision")
                or resultado.get("planRevision") != plan["revision"]
                or resultado.get("voiceRunId") != plan.get("voiceRunId")):
            raise ValueError("El MP4 publicado en Labs pertenece a otra revisión del montaje o de la voz.")
    clips = []
    cuadro = 0
    for x in plan["clips"]:
        if not isinstance(x, dict) or x.get("frameStart") != cuadro:
            raise ValueError(f"El mapa tiene un hueco o solapamiento en el cuadro {cuadro}.")
        cuenta = x.get("frames")
        if type(cuenta) is not int or cuenta <= 0:
            raise ValueError(f"La duración del corte que empieza en el cuadro {cuadro} es inválida.")
        inicio = _numero(x.get("sourceStart"))
        a, b = _numero(x.get("evidenceStart")), _numero(x.get("evidenceEnd"))
        fin = inicio + (1 if x.get("freeze") else cuenta) / FPS_LABS
        if inicio < 0 or a < 0 or b <= a:
            raise ValueError(f"El corte del cuadro {cuadro} tiene tiempos de película inválidos.")
        texto = x.get("text")
        parrafo = x.get("paragraphId")
        if not isinstance(texto, str) or not texto.strip() or not isinstance(parrafo, str) or not parrafo:
            raise ValueError(f"El corte del cuadro {cuadro} no tiene texto y párrafo identificables.")
        clips.append({"n": len(clips) + 1, "inicio": cuadro / FPS_LABS, "fin": (cuadro + cuenta) / FPS_LABS,
                      "id": x.get("id"), "parrafo": parrafo, "texto": texto.strip(), "pelicula": [inicio, fin],
                      "evidencia": [a, b], "coincide": inicio >= a - 0.001 and fin <= b + 0.001,
                      "congelado": bool(x.get("freeze"))})
        cuadro += cuenta
    if not clips or plan.get("totalFrames", cuadro) != cuadro or abs(cuadro / FPS_LABS - duracion) > 0.12:
        raise ValueError("El mapa de Labs y el MP4 tienen duraciones diferentes. Selecciona la misma revisión.")
    return {"version": 1, "revision": plan.get("revision"), "voz_revision": plan.get("voiceRunId"),
            "publicacion": resultado.get("runId") if resultado else None,
            "duracion": cuadro / FPS_LABS, "clips": clips}


def importar(proyecto, mapa: Path, voz: Path, guion: Path, cortes: Path | None = None, voz_mapa: Path | None = None,
             resultado: Path | None = None):
    """Las entradas son copias de la subida; el proyecto tiene nombres de archivo propios."""
    p = proyecto
    datos = archivos.medios(p.origen)
    duracion = archivos.duracion_pista(datos, "video")
    contenido = json.loads(mapa.read_text(encoding="utf-8-sig"))
    plan = plano(contenido, duracion)
    if resultado:
        publicado = json.loads(resultado.read_text(encoding="utf-8-sig"))
        plan = plano({"plan": contenido.get("plan", contenido), "result": publicado}, duracion)
        shutil.copy2(resultado, p.dir / "resultado-original-labs.json")
    original = archivos.medios(voz)
    if abs(archivos.duracion_pista(original, "audio") - plan["duracion"]) > 0.12:
        raise ValueError("El WAV provisional y el mapa tienen duraciones diferentes.")
    comprobar_voz(p.origen, voz, duracion)
    if not guion.stat().st_size:
        raise ValueError("El guion está vacío.")
    if voz_mapa:
        tiempos = json.loads(voz_mapa.read_text(encoding="utf-8-sig"))
        if plan["voz_revision"] and tiempos.get("runId") != plan["voz_revision"]:
            raise ValueError("El mapa de voz no corresponde a la revisión del montaje.")
        if guion.suffix == ".json" and tiempos.get("scriptRevision"):
            revision = json.loads(guion.read_text(encoding="utf-8-sig")).get("revision")
            if revision and revision != tiempos["scriptRevision"]:
                raise ValueError("El guion no corresponde a la revisión de la voz provisional.")
        plan["voz_segmentos"] = tiempos.get("segments", [])
        shutil.copy2(voz_mapa, p.dir / "mapa-voz-labs.json")
    shutil.copy2(mapa, p.dir / "mapa-original-labs.json")
    shutil.copy2(voz, p.dir / "voz-provisional.wav")
    shutil.copy2(guion, p.dir / f"guion-original{guion.suffix}")
    destino = p.dir / "cortes-mudos.mp4"
    if cortes:
        d = archivos.medios(cortes)
        if (any(x["codec_type"] == "audio" for x in d["streams"])
                or abs(archivos.duracion_pista(d, "video") - duracion) > 0.12):
            raise ValueError("Los cortes deben estar mudos y cubrir todo el intervalo del montaje.")
        comprobar_cortes(p.origen, cortes, duracion)
        shutil.copy2(cortes, destino)
    else:
        with archivos.temporal(destino) as tmp:
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(p.origen), "-map", "0:v:0",
                            "-c:v", "copy", "-an", str(tmp)], capture_output=True, check=True)
    p.escribir("paquete-labs.json", plan)
    preparar_auditoria(p, plan)


def preparar_auditoria(p, plan: dict) -> None:
    tomas = plan["clips"]
    hechos = []
    problemas = []
    anteriores = []
    for toma in tomas:
        if not hechos or hechos[-1]["parrafo"] != toma["parrafo"]:
            hechos.append({"id": len(hechos) + 1, "parrafo": toma["parrafo"], "inicio": toma["inicio"],
                           "fin": toma["fin"], "que_pasa": toma["texto"], "importancia": 3, "tomas": [],
                           "emocion": "sin verificar", "personajes": [],
                           "imagen_coincide": True})
        hecho = hechos[-1]
        hecho["fin"] = toma["fin"]
        hecho["tomas"].append(toma["n"])
        hecho["imagen_coincide"] &= toma["coincide"]
        avisos = []
        if not toma["coincide"]:
            avisos.append(("fuera_de_evidencia", "El intervalo de película sale del respaldo declarado por Labs."))
        if toma["congelado"]:
            avisos.append(("imagen_congelada", "Lab conserva aquí un fotograma fijo."))
        for anterior in reversed(anteriores):
            if anterior["parrafo"] != toma["parrafo"] and (
                min(anterior["pelicula"][1], toma["pelicula"][1]) - max(anterior["pelicula"][0], toma["pelicula"][0])
                >= 0.20
            ):
                avisos.append(("revisar_repeticion", f"Repite un intervalo que aparece a los {anterior['inicio']:.2f} s."))
                break
        if toma["fin"] - toma["inicio"] > 3.5:
            avisos.append(("revisar_ritmo", "Plano largo. Revisar si sostiene la acción o conviene recortar."))
        for tipo, detalle in avisos:
            problemas.append({"tipo": tipo, "inicio": toma["inicio"], "fin": toma["fin"],
                              "detalle": f"{detalle} Frase: {toma['texto']}"})
        anteriores.append(toma)
    apertura = hechos[0]
    problemas.insert(0, {"tipo": "revisar_apertura", "inicio": apertura["inicio"], "fin": apertura["fin"],
                         "detalle": f"Primera frase: {apertura['que_pasa']}. Marca dónde empieza la intriga."})
    p.escribir("entender/tomas.json", {"tomas": tomas, "resumen": {}})
    p.escribir("entender/mapa.json", {"completo": True, "hechos": hechos, "personajes": [],
                                      "pelicula": {"titulo_probable": p.estado().get("titulo"), "genero": "",
                                                   "premisa": "", "final": hechos[-1]["que_pasa"]}})
    p.escribir("entender/diagnostico.json", {"problemas": problemas, "duracion": plan["duracion"],
                                             "cuenta": dict(Counter(x["tipo"] for x in problemas)),
                                             "cobertura": len(tomas), "metodo": "mapa de Labs"})
    p.escribir("limpieza.json", {"logo": None, "excluidos": []})
    p.guardar_estado(paso="auditoria", progreso=100, mensaje="Mapa revisado. Comprueba el diagnóstico y continúa.")
