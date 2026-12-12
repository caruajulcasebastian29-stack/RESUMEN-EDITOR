"""Un proyecto = un resumen de la App 1 que la App 2 rehace. Orquesta los pasos y guarda el estado en disco.

Carpeta del proyecto (en Documentos/Resumen Editor/proyectos/<nombre>/):
  origen.mp4          copia del video de la App 1
  entender/           análisis completo: tomas, audio separado, palabras, imagen, mapa de la historia, diagnóstico
  limpieza.json       logo detectado y tramos excluidos (Jhon puede desmarcar)
  fondo.wav           sonido de la película sin la narración robótica (sale de la separación)
  guion.json          narración nueva del mapache
  voz/NNN.wav         una voz por frase
  trabajo/            piezas del montaje
  revision.json       autorrevisión con medidas
  lotes.json          lotes con su estado: pendiente / ok / rehacer + comentario
  resumen.mp4         resultado
  estado.json         paso actual y mensajes para la ventana
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import threading
import time
import traceback
from pathlib import Path
from uuid import uuid4

from . import guion as guion_mod
from . import ajuste_cortes, animacion, archivos, limpieza, lotes, montaje
from .config import estilo

DATOS = Path(os.environ.get("RESUMEN_EDITOR_DATOS", Path.home() / "Documents" / "Resumen Editor"))
PROYECTOS = DATOS / "proyectos"
AJUSTES = DATOS / "ajustes.json"
os.environ.setdefault("RESUMEN_EDITOR_DATOS", str(DATOS))
os.environ.setdefault("RESUMEN_EDITOR_MODELOS", str(DATOS / "modelos"))

REINTENTOS = 3
ESPERA_REINTENTO_S = 60


class Cancelado(Exception):
    """Jhon pulsó «Detener»: el trabajo se corta en el siguiente punto seguro."""


PASOS = ["entender", "limpieza", "guion", "voz", "montaje", "revision", "lotes"]


def ajustes() -> dict:
    base = {"motor_voz": "piper", "acento": "panama", "clave_gemini": "", "voz_base": "Algenib",
            "tamano": [1920, 1080], "mostrar_mapache": False}
    if AJUSTES.exists():
        base.update(json.loads(AJUSTES.read_text(encoding="utf-8")))
    return base


def guardar_ajustes(nuevos: dict) -> None:
    DATOS.mkdir(parents=True, exist_ok=True)
    a = ajustes()
    a.update(nuevos)
    archivos.guardar_json(AJUSTES, a)


def manual() -> dict:
    from .cerebro import aprender
    return json.loads(aprender.MANUAL.read_text(encoding="utf-8")) if aprender.MANUAL.exists() else {}


class Proyecto:
    def __init__(self, carpeta: Path):
        self.dir = Path(carpeta)
        self._hilo: threading.Thread | None = None
        self._parar = threading.Event()
        self.trabajo_fish = False
        self.trabajo_vista_corte = False
        self.guardia = threading.Lock()

    @property
    def trabajando(self) -> bool:
        return self._hilo is not None and self._hilo.is_alive()

    def revisar_parada(self) -> None:
        if self._parar.is_set():
            raise Cancelado()

    def detener(self) -> None:
        if self.trabajando:
            self._parar.set()
            if self.trabajo_fish or self.trabajo_vista_corte:
                return
            self.guardar_estado(mensaje="Pausando… (termina el paso que está haciendo y se guarda)")

    def eliminar(self) -> None:
        """Borra el proyecto entero. Si está trabajando, primero lo detiene."""
        if self.trabajando:
            self._parar.set()
            self._hilo.join(timeout=120)
            if self.trabajando:
                raise RuntimeError("El proyecto sigue ocupado en un paso largo; prueba otra vez en un minuto.")
        shutil.rmtree(self.dir, ignore_errors=True)

    # ---------- creación y estado ----------
    @classmethod
    def crear(cls, video: Path, nombre: str | None = None, *, mover=False) -> "Proyecto":
        nombre = nombre or Path(video).stem
        carpeta = PROYECTOS / uuid4().hex
        carpeta.mkdir(parents=True)
        destino = carpeta / "origen.mp4"
        try:
            if mover:
                video.replace(destino)
            else:
                shutil.copy2(video, destino)
            p = cls(carpeta)
            p.guardar_estado(titulo=nombre, paso="creado", progreso=0, mensaje="Proyecto creado")
        except Exception:
            shutil.rmtree(carpeta, ignore_errors=True)
            raise
        return p

    @property
    def origen(self) -> Path:
        return self.dir / "origen.mp4"

    @property
    def analisis(self) -> Path:
        return self.dir / "entender"

    def leer(self, nombre: str, defecto=None):
        ruta = self.dir / nombre
        return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else defecto

    def escribir(self, nombre: str, datos) -> None:
        archivos.guardar_json(self.dir / nombre, datos)

    def _registro(self, nombre):
        try:
            return self.leer(nombre, {})
        except (OSError, ValueError):
            return {}  # un registro intermedio corrupto se regenera

    def estado(self) -> dict:
        return self.leer("estado.json", {"paso": "creado", "progreso": 0, "mensaje": ""})

    def guardar_estado(self, **campos) -> None:
        e = self.estado() if (self.dir / "estado.json").exists() else {}
        e.update(campos)
        self.escribir("estado.json", e)

    def _aviso(self, paso: str):
        def aviso(mensaje, progreso):
            self.revisar_parada()
            self.guardar_estado(paso=paso, mensaje=mensaje, progreso=round(progreso, 2))
        return aviso

    # ---------- pasos ----------
    def entender(self) -> dict:
        from .cerebro import entender
        datos = entender.entender(self.origen, self.analisis, manual(), aviso=self._aviso("entender"))
        musica = self.analisis / "musica.wav"
        if musica.exists() and not (self.dir / "fondo.wav").exists():
            shutil.copy2(musica, self.dir / "fondo.wav")
        return datos

    def limpiar(self) -> None:
        self.guardar_estado(paso="limpieza", mensaje="Buscando logos y publicidad…", progreso=0)
        pal = self.leer("entender/palabras.json", {"tramos": []})
        excluidos = limpieza.tramos_autopromocion([t for t in pal["tramos"]])
        self.escribir("limpieza.json", {"logo": limpieza.detectar_logo(self.origen), "excluidos": excluidos})

    def escribir_guion(self) -> None:
        from .cerebro import escribir
        mapa = self.leer("entender/mapa.json")
        escribir.escribir(self.dir, mapa, manual(), aviso=self._aviso("guion"))
        _, frases = guion_mod.cargar(self.dir / "guion.json")
        self.guardar_estado(avisos_guion=guion_mod.revisar(frases, mapa["hechos"][-1]["fin"] if mapa["hechos"] else 60))

    def _motor_voz(self):
        from . import voz
        a = ajustes()
        if a["motor_voz"] == "piper":
            from .cerebro import modelos
            if importlib.util.find_spec("piper") is None:
                raise RuntimeError(voz.FALTA_PIPER)
            return voz.VozPiper(modelos.ruta("piper_es", aviso=self._aviso("voz")))
        if a["motor_voz"] == "gemini" and a["clave_gemini"]:
            return voz.VozGemini(a["clave_gemini"], a["voz_base"])
        if a["motor_voz"] == "prueba":
            return voz.VozPrueba(Path(os.environ["RESUMEN_EDITOR_MODELOS"]) / "vits-coqui-es-css10")
        return voz.VozGenerica(a["acento"])

    def generar_voz(self, solo: set[int] | None = None) -> None:
        self.guardar_estado(paso="voz", mensaje="Grabando la voz…", progreso=0)
        motor = None
        opciones = ajustes()
        perfil = {"version": 2, **{k: opciones[k] for k in ("motor_voz", "acento", "voz_base")}}
        _, frases = guion_mod.cargar(self.dir / "guion.json")
        for i, f in enumerate(frases):
            destino = self.dir / "voz" / f"{f.id:03d}.wav"
            if solo is not None and f.id not in solo:
                continue
            self.revisar_parada()
            registro = f"voz/{f.id:03d}.json"
            firma = {"texto": f.hablado, "emocion": f.emocion, "velocidad": f.velocidad, "motor": perfil}
            cache = self._registro(registro)
            if (destino.is_file() and destino.stat().st_size > 44 and cache.get("firma") == firma
                    and cache.get("sha256") == archivos.huella(destino)):
                continue
            if motor is None:
                motor = self._motor_voz()
            with archivos.temporal(destino) as temporal:
                motor.generar(f, temporal)
                archivos.duracion_pista(archivos.medios(temporal), "audio")
                archivos.decodificar(temporal, "0:a:0")
            self.escribir(registro, {"firma": firma, "sha256": archivos.huella(destino),
                                     "limites": getattr(motor, "limites", [])})
            self.guardar_estado(progreso=round(100 * (i + 1) / len(frases), 2))

    def _elector(self, excluidos=()):
        from .cerebro.cortes import Elector
        return Elector(self.leer("entender/tomas.json")["tomas"], self.leer("entender/imagen.json", []),
                        self.leer("entender/diagnostico.json", {}), manual(), excluidos=excluidos)

    def montar(self, solo: set[int] | None = None, *, voz_externa=False, avance=None, avisos_lotes=None, vista=None) -> None:
        if vista is None:
            self.guardar_estado(paso="montaje", mensaje="Armando el video…", progreso=0, montaje_pendiente=True)
        limp = self.leer("limpieza.json")
        excluidos = [x for x in limp["excluidos"] if not x.get("desmarcado")]
        fondo = self.dir / "fondo.wav"
        _, frases = guion_mod.cargar(self.dir / "guion.json")
        tam = tuple(ajustes()["tamano"])
        elector = self._elector(excluidos)
        opciones = ajustes()
        paquete = self.leer("paquete-labs.json")
        fuente = self.dir / "cortes-mudos.mp4" if paquete else self.origen
        fondo = fondo if not paquete and fondo.exists() else None
        pista_pelicula = self.dir / "sonido/original.audio"
        audio_pausa = pista_pelicula if pista_pelicula.is_file() else fondo
        clips_labs = paquete["clips"] if paquete else None
        recursos_mapache = {}
        if opciones["mostrar_mapache"]:
            for nombre in ("giro", "interpretacion", "reacciones", "set"):
                recurso = animacion.RECURSOS / f"{nombre}.webp"
                recursos_mapache[nombre] = archivos.huella(recurso) if recurso.is_file() else None
        firma_global = {"version": 6, "limpieza": limp, "tamano": list(tam), "mapache": opciones["mostrar_mapache"],
                        "recursos_mapache": recursos_mapache,
                        "origen": archivos.huella(fuente), "fondo": archivos.huella(fondo) if fondo else None,
                        "tomas": archivos.huella(self.analisis / "tomas.json"),
                        "diagnostico": archivos.huella(self.analisis / "diagnostico.json"), "manual": manual()}
        partes = []
        piezas = []
        recalcular = False
        ajustes_corte = self.leer("ajustes-cortes.json", {})
        avisos_lotes = dict(avisos_lotes or {})
        for i, f in enumerate(frases):
            self.revisar_parada()
            if vista and vista[0] != f.id:
                continue
            trabajo = vista[2] if vista else self.dir / "trabajo"
            pieza = self.dir / "trabajo" / f"frase_{f.id:03d}.mp4"
            hecha = self.dir / "trabajo" / f"frase_{f.id:03d}.json"
            audio = self.dir / "trabajo" / f"audio_{f.id:03d}.wav"
            voz = self.dir / "voz" / f"{f.id:03d}.wav"
            firma = {"global": firma_global, "voz": archivos.huella(voz), "texto": f.texto,
                     "fuentes": f.fuentes or [list(f.fuente)], "emocion": f.emocion}
            registro_voz = self._registro(f"voz/{f.id:03d}.json")
            voz_final = registro_voz if voz_externa else None
            if voz_final:
                firma["voz_final"] = voz_final
            if f.ancla is not None:
                if f.ancla_voz and firma["voz"] != f.ancla_voz:
                    raise ValueError(f"La voz de la frase {f.id} cambió. Vuelve a confirmar su momento imprescindible.")
                firma["ancla"] = f.ancla
                firma["montaje_ancla"] = 2
            cache = self._registro(f"trabajo/{hecha.name}")
            ajuste = vista[1] if vista else ajustes_corte.get(str(f.id))
            if ajuste and voz_externa:
                dur = voz_final["cuadros"] / montaje.FPS
                try:
                    _, pausa = ajuste_cortes.resolver(f, ajuste, dur, excluidos, audio_pausa, montaje.FPS,
                                                      elector=elector, dur_voz=voz_final["fin_hablado"])
                    if pausa:
                        ajuste_cortes.segundo_audio(pausa[0], pausa[1], clips_labs)
                except ValueError as problema:
                    avisos_lotes[f.id] = [*avisos_lotes.get(f.id, []),
                                          str(problema) + " Revisa el corte ajustado con la voz final."]
                    ajuste = None
            if ajuste:
                firma["ajuste_corte"] = ajuste
                if ajuste.get("pausa") and audio_pausa:
                    firma["audio_pausa"] = archivos.huella(audio_pausa)
            previo = cache.get("firma", {})
            solo_ajuste = (bool(ajuste) and bool(cache.get("azar"))
                           and {k: v for k, v in firma.items() if k not in {"ajuste_corte", "audio_pausa"}} ==
                               {k: v for k, v in previo.items() if k not in {"ajuste_corte", "audio_pausa"}})
            if (not vista and not recalcular and pieza.is_file() and previo == firma
                    and cache.get("sha256") == archivos.huella(pieza) and audio.is_file()
                    and cache.get("pcm_sha256") == archivos.huella(audio) and not (solo and f.id in solo)):
                elector.usadas.update(cache["usadas"])
                elector.azar.setstate((3, tuple(cache["azar"]), None))
            else:
                recalcular = recalcular or not solo_ajuste
                if solo_ajuste:
                    elector.usadas.update(cache["usadas"])
                    elector.azar.setstate((3, tuple(cache["azar"]), None))
                montaje.montar_frase(f, voz, fuente, [], excluidos, limp["logo"], tam, trabajo, fondo,
                                     elector=elector, mapache=opciones["mostrar_mapache"], firma=firma,
                                     limites=registro_voz.get("limites"), voz_final=voz_final, ajuste=ajuste,
                                     audio_pausa=audio_pausa, clips_labs=clips_labs)
                if vista:
                    return
                cache = self._registro(f"trabajo/{hecha.name}")
            partes.append(pieza)
            piezas.append((pieza, audio, round(cache["dur"] * montaje.FPS)))
            progreso = round(100 * (i + 1) / len(frases), 2)
            self.guardar_estado(progreso=progreso)
            if avance:
                avance(f"Montando frase {i + 1} de {len(frases)}…", progreso)
        if vista:
            raise ValueError("Esa frase ya no está en el guion.")
        self.revisar_parada()
        montaje.unir_resumen(piezas, self.dir / "resumen.mp4", self.revisar_parada)
        self.revisar()
        self.preparar_lotes(partes, frases, avisos=avisos_lotes)
        self.guardar_estado(montaje_pendiente=False)

    def revisar(self) -> dict:
        """Autorrevisión: mide el resultado contra lo aprendido de las referencias."""
        from .cerebro import tomas as T
        self.guardar_estado(paso="revision", mensaje="Revisando el resultado…", progreso=0)
        carpeta = self.dir / "revision"
        carpeta.mkdir(exist_ok=True)
        (carpeta / "tomas.json").unlink(missing_ok=True)
        dur = montaje.duracion_audio(self.dir / "resumen.mp4")
        r = T.analizar(self.dir / "resumen.mp4", carpeta, dur)["resumen"]
        m = manual()
        ref = (m.get("cortes_por_minuto") or {}).get("mediana")
        datos = {"cortes_por_minuto": r["cortes_por_minuto"], "referencia_cortes_por_minuto": ref,
                 "toma_mas_larga_s": r["duracion_toma"]["max"], "duracion_s": round(dur, 1),
                 "ritmo_ok": (abs(r["cortes_por_minuto"] - ref) <= ref * 0.25) if ref else None}
        self.escribir("revision.json", datos)
        return datos

    def preparar_lotes(self, partes: list[Path], frases, *, avisos=None) -> None:
        durs = [montaje.duracion_audio(p) for p in partes]
        anteriores = {tuple(l["frases"]): l for l in self.leer("lotes.json", [])}
        anteriores_huellas = {}
        if any("firma" not in l for l in anteriores.values()):
            for ids, l in anteriores.items():
                archivo = self.dir / "trabajo" / l["archivo"]
                if archivo.is_file():
                    anteriores_huellas[ids] = archivos.huella(archivo)
        grupos = lotes.partir(durs)
        firmas = [archivos.huella(p) for p in partes]
        datos, huellas_nuevas, t = [], {}, 0.0
        for n, g in enumerate(grupos, 1):
            ids = [frases[i].id for i in g]
            dur = sum(durs[i] for i in g)
            archivo = f"lote_{n:02d}.mp4"
            salida = self.dir / "trabajo" / archivo
            firma = {"piezas": [firmas[i] for i in g],
                     "entrada": firmas[g[0] - 1] if g[0] else None,
                     "salida": firmas[g[-1] + 1] if g[-1] + 1 < len(partes) else None}
            previo = anteriores.get(tuple(ids), {})
            if (previo.get("archivo") != archivo or previo.get("firma", {}).get("piezas") != firma["piezas"]
                    or not salida.is_file() or previo.get("archivo_sha256") != archivos.huella(salida)):
                montaje.unir([partes[i] for i in g], salida)
            huella_lote = archivos.huella(salida) if salida.is_file() else None
            if anteriores_huellas and huella_lote:
                huellas_nuevas[tuple(ids)] = huella_lote
            alertas = [f"Frase {i} · {aviso}" for i in ids for aviso in (avisos or {}).get(i, [])]
            datos.append({"n": n, "frases": ids, "inicio": round(t, 2), "dur": round(dur, 2),
                          "archivo": archivo, "archivo_sha256": huella_lote, "firma": firma, "avisos": alertas})
            t += dur
        orden_anterior = list(anteriores)
        for indice, lote in enumerate(datos):
            ids = tuple(lote["frases"])
            previo = anteriores.get(ids, {})
            misma_firma = previo.get("firma") == lote["firma"]
            if previo and "firma" not in previo and ids in huellas_nuevas:
                pos = orden_anterior.index(ids)
                borde = max(0, indice - 1)
                vecinos = [tuple(l["frases"]) for l in datos[borde:indice + 2]]
                mismos_vecinos = vecinos == orden_anterior[max(0, pos - 1):pos + 2]
                misma_firma = (mismos_vecinos and lote["inicio"] == previo.get("inicio")
                               and all(k in huellas_nuevas and huellas_nuevas[k] == anteriores_huellas.get(k)
                                       for k in vecinos))
            if not misma_firma:
                previo = {}
            lote.update(estado=previo.get("estado", "pendiente"), comentario=previo.get("comentario", ""))
        self.escribir("lotes.json", datos)
        self.guardar_estado(paso="lotes", progreso=100, mensaje="Listo para revisar por lotes")

    def marcar_lote(self, n: int, ok: bool, comentario: str = "") -> None:
        datos = self.leer("lotes.json")
        guion = self.leer("guion.json")
        por_id = {f["id"]: f for f in guion["frases"]}
        for l in datos:
            if l["n"] == n:
                l["estado"], l["comentario"] = ("ok" if ok else "rehacer"), comentario
                lotes.aprender([por_id[i]["texto"] for i in l["frases"]], ok, comentario)
        self.escribir("lotes.json", datos)

    def rehacer_marcados(self) -> None:
        from .cerebro import escribir
        datos = self.leer("lotes.json")
        guion = self.leer("guion.json")
        mapa = self.leer("entender/mapa.json")
        frases = list(guion["frases"])
        siguiente_id = max(f["id"] for f in frases) + 1
        rehechos: set[int] = set()
        for l in [x for x in datos if x["estado"] == "rehacer"]:
            self.guardar_estado(paso="rehacer", mensaje=f"Rehaciendo el lote {l['n']}…")
            idx = [i for i, f in enumerate(frases) if f["id"] in l["frases"]]
            anterior = frases[idx[0] - 1]["texto"] if idx[0] > 0 else ""
            siguiente = frases[idx[-1] + 1]["texto"] if idx[-1] + 1 < len(frases) else ""
            nuevas = escribir.rehacer([frases[i] for i in idx], mapa, manual(), l["comentario"], anterior, siguiente)
            for f in nuevas:
                f["id"] = siguiente_id
                rehechos.add(siguiente_id)
                siguiente_id += 1
            frases[idx[0]:idx[-1] + 1] = nuevas
        guion["frases"] = frases
        self.guardar_estado(montaje_pendiente=True)
        self.escribir("guion.json", guion)
        self.generar_voz(solo=rehechos)
        self.montar(solo=rehechos)

    def exportar(self, formato: str = "youtube", partes: int = 1, aviso=None, parar=None) -> list[Path]:
        """Exporta el resumen. `aviso(mensaje, progreso)` informa el avance; si `parar` se activa, se corta."""
        if self.trabajando or self.estado().get("montaje_pendiente"):
            raise RuntimeError("Termina de actualizar el montaje antes de exportar.")
        if formato == "editable":
            from . import editorial

            def comprobar_parada():
                if parar is not None and parar.is_set():
                    raise Cancelado()

            return editorial.exportar(self, aviso or (lambda *_: None), comprobar_parada)
        cfg = estilo("montaje")["exportar"]
        W, H = cfg[formato]
        origen = self.dir / "resumen.mp4"
        if not origen.exists():
            raise RuntimeError("Todavía no hay resumen armado para exportar.")
        dur = montaje.duracion_audio(origen)
        salidas = []
        for i in range(partes):
            destino = self.dir / f"{self.dir.name}_{formato}{'_parte' + str(i + 1) if partes > 1 else ''}.mp4"
            if formato == "tiktok":  # vertical: imagen al centro con fondo desenfocado
                vf = (f"split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=20[f];"
                      f"[b]scale={W}:-2[c];[f][c]overlay=(W-w)/2:(H-h)/2")
            else:
                vf = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2"
            largo = dur / partes
            temporal = destino.with_suffix(".parcial.mp4")
            p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-nostats", "-progress", "pipe:1", "-y",
                                  "-ss", f"{dur * i / partes:.2f}", "-t", f"{largo:.2f}", "-i", str(origen),
                                  "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-c:a", "aac",
                                  "-b:a", "192k", str(temporal)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                for linea in p.stdout:
                    if parar is not None and parar.is_set():
                        p.kill()
                        raise Cancelado()
                    if linea.startswith("out_time_us=") and aviso:
                        try:
                            hecho = int(linea.split("=")[1]) / 1e6
                        except ValueError:
                            continue
                        aviso(f"Exportando para {'TikTok' if formato == 'tiktok' else 'YouTube'}"
                              f"{f' (parte {i + 1} de {partes})' if partes > 1 else ''}",
                              100 * (i + min(1, hecho / max(largo, 0.1))) / partes)
                p.wait()
                if p.returncode != 0:
                    raise RuntimeError("FFmpeg no pudo exportar: " + (p.stderr.read() or "")[-400:])
            except BaseException:
                if p.poll() is None:
                    p.kill()
                    p.wait()
                temporal.unlink(missing_ok=True)
                raise
            try:
                archivos.verificar_av(temporal, largo)
                archivos.decodificar(temporal, "0:v:0", "0:a:0")
                if parar is not None and parar.is_set():
                    raise Cancelado()
                temporal.replace(destino)
            finally:
                temporal.unlink(missing_ok=True)
            salidas.append(destino)
        return salidas

    # ---------- en segundo plano ----------
    def correr_todo(self) -> None:
        if self.trabajando:
            return
        self._parar.clear()

        def trabajo():
            from .turno import turno

            def hacer():
                with turno(revisar=self.revisar_parada,
                           esperando=lambda: self.guardar_estado(
                               mensaje="Esperando su turno: la IA está ocupada con otra tarea. Empieza sola al terminar.",
                               error=None)):
                    if not (self.analisis / "diagnostico.json").exists():
                        self.entender()
                    if not (self.dir / "limpieza.json").exists():
                        self.limpiar()
                    if not (self.dir / "guion.json").exists():
                        self.escribir_guion()
                    self.generar_voz()
                    self.montar()
            try:
                for intento in range(REINTENTOS):  # si algo pasajero falla, sigue solo desde donde quedó
                    try:
                        hacer()
                        break
                    except (Cancelado, ValueError):
                        raise
                    except Exception as e:
                        if intento == REINTENTOS - 1:
                            raise
                        for falta in range(ESPERA_REINTENTO_S, 0, -1):
                            self.revisar_parada()
                            self.guardar_estado(mensaje=f"Algo falló ({str(e)[:160]}). Lo reintento solo en {falta} s, "
                                                        f"desde donde quedó (intento {intento + 2} de {REINTENTOS}).")
                            time.sleep(1)
            except Cancelado:
                if self.dir.exists():
                    self.guardar_estado(mensaje="En pausa. Lo hecho hasta aquí está guardado; «Reanudar» sigue desde ahí.",
                                        detenido=True)
            except Exception as e:  # el error se muestra en la ventana, no en una consola
                if self.dir.exists():
                    self.guardar_estado(error=f"{e}", detalle=traceback.format_exc()[-1500:])
        self._hilo = threading.Thread(target=trabajo, daemon=True)
        self._hilo.start()


def listar() -> list[dict]:
    if not PROYECTOS.exists():
        return []
    return [{"nombre": d.name, **Proyecto(d).estado()} for d in sorted(PROYECTOS.iterdir()) if d.is_dir()]
