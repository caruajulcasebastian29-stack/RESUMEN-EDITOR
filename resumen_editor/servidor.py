"""Ventana de la aplicación: servidor local + página en el navegador.

Al abrir el programa se levanta en http://127.0.0.1:8765 y se abre solo. No se usa consola.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import threading
import webbrowser

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from fastapi import Request
from fastapi.responses import JSONResponse

from . import acabado, ajuste_cortes, archivos, fish, laboratorio, proyecto as P
from .config import RAIZ
from .guion import validar_ancla
from .turno import TURNO as _turno, turno

app = FastAPI(title="Resumen Editor")
_servidor = None
_cerrando = threading.Event()
_guardia_cierre = threading.Lock()


@app.middleware("http")
async def evitar_trabajos_al_cerrar(request: Request, call_next):
    origen = request.headers.get("origin")
    if origen and request.method not in {"GET", "HEAD", "OPTIONS"}:
        from urllib.parse import urlsplit
        remoto = urlsplit(origen).netloc.lower()
        if remoto != request.headers.get("host", "").lower() or urlsplit(origen).hostname not in {"localhost", "127.0.0.1", "::1"}:
            return JSONResponse(status_code=403, content={"detail": "Abre Resumen Editor desde su ventana."})
    if _cerrando.is_set() and request.method not in {"GET", "HEAD", "OPTIONS"} and request.url.path != "/api/salir":
        return JSONResponse(status_code=409, content={"detail": "La app se está cerrando."})
    return await call_next(request)


@app.exception_handler(Exception)
async def _cualquier_error(request: Request, exc: Exception):
    """Si algo se rompe, la ventana recibe un mensaje claro y el detalle queda en registro.txt."""
    import traceback
    print(f"[error] {request.method} {request.url.path}: {exc}\n{traceback.format_exc()}", flush=True)
    return JSONResponse(status_code=500, content={"detail": f"Algo falló: {exc}"})
INTERFAZ = RAIZ / "interfaz" / "index.html"
_abiertos: dict[str, P.Proyecto] = {}


def _p(nombre: str) -> P.Proyecto:
    carpeta = P.PROYECTOS / nombre
    if not carpeta.is_dir():
        raise HTTPException(404, "No existe ese proyecto")
    return _abiertos.setdefault(nombre, P.Proyecto(carpeta))


@app.get("/", response_class=HTMLResponse)
def inicio():
    return INTERFAZ.read_text(encoding="utf-8")


@app.get("/estudio.css")
def estilo_estudio():
    return FileResponse(INTERFAZ.with_name("estudio.css"), media_type="text/css")


@app.get("/estudio/imagen/{nombre}")
def imagen_estudio(nombre: str):
    recursos = {"taller.webp": "set.webp", "mapache.webp": "giro.webp"}
    if nombre not in recursos:
        raise HTTPException(404)
    origen = RAIZ / "recursos" / "mapache_render" / recursos[nombre]
    if not origen.is_file():
        raise HTTPException(404)
    return FileResponse(origen, media_type="image/webp")


@app.get("/api/proyectos")
def proyectos():
    return P.listar()


@app.post("/api/proyectos")
async def nuevo(video: UploadFile = File(...)):
    P.DATOS.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=P.DATOS) as carpeta:
        temporal = _guardar_subida(Path(carpeta), video, "video")
        try:
            archivos.duracion_pista(archivos.medios(temporal), "video")
        except Exception as error:
            raise HTTPException(422, "El archivo no tiene una pista de video válida.") from error
        p = P.Proyecto.crear(temporal, _nombre_subida(video), mover=True)
    _abiertos[p.dir.name] = p
    p.correr_todo()
    return {"nombre": p.dir.name}


def _nombre_subida(archivo: UploadFile) -> str:
    return Path((archivo.filename or "Video").replace("\\", "/")).stem[:140]


def _guardar_subida(carpeta: Path, archivo: UploadFile, nombre: str) -> Path:
    original = Path((archivo.filename or "").replace("\\", "/")).name
    extension = Path(original).suffix.lower()
    if len(extension) > 12:
        raise HTTPException(422, "La extensión del archivo es inválida.")
    destino = carpeta / (nombre + extension)
    with destino.open("wb") as salida:
        shutil.copyfileobj(archivo.file, salida)
    return destino


@app.post("/api/proyectos/labs")
def nuevo_labs(video: UploadFile = File(...), mapa: UploadFile = File(...), voz: UploadFile = File(...),
               guion: UploadFile = File(...), cortes: UploadFile | None = File(None),
               mapa_voz: UploadFile | None = File(None), resultado: UploadFile | None = File(None)):
    P.DATOS.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=P.DATOS) as carpeta:
        carpeta = Path(carpeta)
        video_local = _guardar_subida(carpeta, video, "video")
        datos = [_guardar_subida(carpeta, archivo, campo) if archivo else None for campo, archivo in
                 (("mapa", mapa), ("voz", voz), ("guion", guion), ("cortes", cortes), ("mapa-voz", mapa_voz),
                  ("resultado", resultado))]
        p = P.Proyecto.crear(video_local, _nombre_subida(video), mover=True)
        try:
            laboratorio.importar(p, *datos)
        except Exception as error:
            p.eliminar()
            raise HTTPException(422, f"No se pudo importar el paquete de Labs. {error}") from error
    _abiertos[p.dir.name] = p
    return {"nombre": p.dir.name}


@app.get("/api/proyectos/{nombre}")
def estado(nombre: str):
    p = _p(nombre)
    mapa = p.leer("entender/mapa.json")
    e = p.estado()
    e["interrumpido"] = (not p.trabajando and not e.get("error") and not e.get("detenido")
                          and e.get("paso") not in ("lotes", "creado", "auditoria"))
    return {"estado": e, "trabajando": p.trabajando, "limpieza": p.leer("limpieza.json"), "guion": p.leer("guion.json"),
            "lotes": p.leer("lotes.json", []), "diagnostico": p.leer("entender/diagnostico.json"),
            "pelicula": (mapa or {}).get("pelicula"), "revision": p.leer("revision.json"),
            "fish": fish.datos(p), "trabajo_fish": p.trabajo_fish}


@app.post("/api/proyectos/{nombre}/continuar")
def continuar(nombre: str):
    p = _p(nombre)
    with p.guardia:
        if p.trabajando:
            raise HTTPException(409, "El proyecto ya está trabajando.")
        p.guardar_estado(error=None, detenido=False)
        p.correr_todo()
        return {"ok": True}


@app.post("/api/proyectos/{nombre}/frases/{numero}")
def editar_frase(nombre: str, numero: int, texto: str = Form(...), ancla: str | None = Form(None)):
    p = _p(nombre)
    with p.guardia:
        if p.trabajando or ((ex := _exportes.get(nombre)) and ex["hilo"].is_alive()):
            raise HTTPException(409, "Pausa el trabajo antes de editar el guion.")
        texto = texto.strip()
        if not texto or len(texto) > 1200:
            raise HTTPException(422, "Escribe entre 1 y 1200 caracteres para la frase.")
        guion = p.leer("guion.json", {})
        frase = next((f for f in guion.get("frases", []) if f["id"] == numero), None)
        if frase is None:
            raise HTTPException(404, "No se encontró esa frase.")
        cambio_texto = texto != frase["texto"]
        anterior = frase.get("ancla")
        if ancla is not None:
            try:
                datos = json.loads(ancla)
                nueva = None if datos is None else validar_ancla(datos)
            except (json.JSONDecodeError, ValueError) as e:
                raise HTTPException(422, "Revisa los segundos del momento imprescindible.") from e
        else:
            nueva = None if cambio_texto else anterior
        marca_voz = frase.get("ancla_voz") if nueva is not None else None
        if ancla is not None and nueva is not None:
            voz = p.dir / f"voz/{numero:03d}.wav"
            if cambio_texto or not voz.is_file():
                raise HTTPException(409, "Genera la voz de esta frase antes de confirmar su momento imprescindible.")
            marca_voz = archivos.huella(voz)
        if cambio_texto or nueva != anterior or marca_voz != frase.get("ancla_voz"):
            frase["texto"] = texto
            if nueva is None:
                frase.pop("ancla", None)
                frase.pop("ancla_voz", None)
            else:
                frase["ancla"] = nueva
                frase["ancla_voz"] = marca_voz
            p.escribir("guion.json", guion)
            mensaje = ("Al cambiar la frase, vuelve a comprobar su momento imprescindible. " if cambio_texto and anterior
                       else "Guion actualizado. ")
            p.guardar_estado(mensaje=mensaje + "Pulsa Reanudar para actualizar el montaje.",
                             montaje_pendiente=True, detenido=True, error=None)
        return {"ok": True}


@app.post("/api/proyectos/{nombre}/pausar")
@app.post("/api/proyectos/{nombre}/detener")
def detener(nombre: str):
    p = _p(nombre)
    with p.guardia:
        p.detener()
        return {"ok": True}


@app.delete("/api/proyectos/{nombre}")
def eliminar(nombre: str):
    p = _p(nombre)
    with p.guardia:
        try:
            p.eliminar()
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        _abiertos.pop(nombre, None)
        return {"ok": True}


@app.post("/api/proyectos/{nombre}/excluido/{i}")
def alternar_excluido(nombre: str, i: int):
    """Jhon desmarca (o vuelve a marcar) un tramo que la app creyó publicidad."""
    p = _p(nombre)
    with p.guardia:
        if p.trabajando:
            raise HTTPException(409, "Pausa el montaje antes de cambiar los tramos excluidos.")
        limp = p.leer("limpieza.json")
        if not limp or not 0 <= i < len(limp["excluidos"]):
            raise HTTPException(404, "Ese tramo excluido no existe.")
        limp["excluidos"][i]["desmarcado"] = not limp["excluidos"][i].get("desmarcado", False)
        p.escribir("limpieza.json", limp)
        p.guardar_estado(mensaje="Cambiaste los tramos excluidos. Pulsa Reanudar para actualizar el montaje.",
                         montaje_pendiente=True, detenido=True)
        return limp


@app.post("/api/proyectos/{nombre}/lotes/{n}")
def marcar(nombre: str, n: int, ok: bool = Form(...), comentario: str = Form("")):
    _p(nombre).marcar_lote(n, ok, comentario)
    return {"ok": True}


@app.post("/api/proyectos/{nombre}/rehacer")
def rehacer(nombre: str):
    p = _p(nombre)
    with p.guardia:

        if p.trabajando:
            raise HTTPException(409, "El proyecto ya está trabajando")
        p._parar.clear()

        def trabajo():
            try:
                with turno(revisar=p.revisar_parada,
                           esperando=lambda: p.guardar_estado(mensaje="Esperando su turno: la IA está ocupada con otra tarea.")):
                    p.rehacer_marcados()
            except P.Cancelado:
                p.guardar_estado(mensaje="Detenido.", detenido=True)
            except Exception as e:
                p.guardar_estado(error=str(e))
        p._hilo = threading.Thread(target=trabajo, daemon=True)
        p._hilo.start()
        return {"ok": True}


_exportes: dict[str, dict] = {}


@app.post("/api/proyectos/{nombre}/exportar")
def exportar(nombre: str, formato: str = Form("youtube"), partes: int = Form(1), grafico: str = Form("")):
    p = _p(nombre)
    with p.guardia:
        if formato not in {"youtube", "tiktok", "editable", "acabado", "vista_grafico"}:
            raise HTTPException(422, "El formato de exportación no es válido.")
        if p.trabajando or p.estado().get("montaje_pendiente"):
            raise HTTPException(409, "Termina de actualizar el montaje antes de exportar.")
        ex = _exportes.get(nombre)
        if ex and ex["hilo"].is_alive():
            raise HTTPException(409, "Ya está exportando; espera o cancélalo.")
        parar = threading.Event()
        ex = {"parar": parar, "estado": {"mensaje": "Empezando a exportar…", "progreso": 0, "formato": formato,
                                          "partes": max(1, min(6, partes)), "grafico": grafico if isinstance(grafico, str) else ""}}

        def aviso(m, pr):
            ex["estado"].update(mensaje=m, progreso=round(pr, 2))

        def trabajo():
            try:
                if formato in {"acabado", "vista_grafico"}:
                    def revisar():
                        if parar.is_set():
                            raise P.Cancelado()
                    salidas = (acabado.vista(p, grafico, aviso, revisar) if formato == "vista_grafico"
                               else acabado.exportar(p, aviso, revisar))
                else:
                    salidas = p.exportar(formato, ex["estado"]["partes"], aviso=aviso, parar=parar)
                ex["estado"].update(mensaje="Listo", progreso=100, archivos=[str(x) for x in salidas],
                                    descargas=[x.relative_to(p.dir).as_posix() for x in salidas], error=None)
            except P.Cancelado:
                ex["estado"].update(mensaje="Exportación cancelada.", progreso=0, cancelado=True)
            except Exception as e:
                ex["estado"].update(error=f"No se pudo exportar: {e}", progreso=0)
        ex["hilo"] = threading.Thread(target=trabajo, daemon=True)
        _exportes[nombre] = ex
        ex["hilo"].start()
        return {"ok": True}


@app.get("/api/proyectos/{nombre}/exportar")
def ver_exportar(nombre: str):
    ex = _exportes.get(nombre)
    if not ex:
        return {}
    return dict(ex["estado"], trabajando=ex["hilo"].is_alive())


@app.post("/api/proyectos/{nombre}/exportar/cancelar")
def cancelar_exportar(nombre: str):
    ex = _exportes.get(nombre)
    if ex:
        ex["parar"].set()
    return {"ok": True}


@app.get("/api/proyectos/{nombre}/fish/guion")
def guion_fish(nombre: str):
    try:
        return fish.copiar(_p(nombre))
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@app.post("/api/proyectos/{nombre}/fish")
def importar_fish(nombre: str, audio: UploadFile = File(...), guion: str = Form(...)):
    p = _p(nombre)
    with p.guardia:
        if p.trabajando or ((ex := _exportes.get(nombre)) and ex["hilo"].is_alive()):
            raise HTTPException(409, "Espera a que termine el trabajo del proyecto.")
        try:
            fish.importar(p, audio.file, audio.filename, guion)
            fish.iniciar(p)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
    return {"ok": True}


@app.post("/api/proyectos/{nombre}/fish/{accion}")
def controlar_fish(nombre: str, accion: str):
    p = _p(nombre)
    with p.guardia:
        if accion == "pausar" and p.trabajo_fish:
            p.detener()
        elif accion == "reanudar" and not p.trabajando:
            try:
                fish.iniciar(p)
            except ValueError as error:
                raise HTTPException(409, str(error)) from error
        elif accion == "cancelar" and not p.trabajando:
            e = p.leer(fish.ESTADO, {})
            if e.get("pendiente"):
                p.escribir(fish.ESTADO, dict(e, pendiente=None, estado="cancelada",
                                           mensaje="Se descartó la grabación pendiente.", progreso=0))
                shutil.rmtree(p.dir / fish.CARPETA / e["pendiente"], ignore_errors=True)
        else:
            raise HTTPException(409, "La acción no está disponible durante este trabajo.")
    return {"ok": True}


@app.post("/api/proyectos/{nombre}/fish/marcas/{revision}")
def marcar_voz_fish(nombre: str, revision: str, marcas: dict):
    p = _p(nombre)
    with p.guardia:
        try:
            fish.guardar_marcas(p, revision, marcas)
            fish.iniciar(p)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
    return {"ok": True}


@app.post("/api/proyectos/{nombre}/fish/lotes/{n}")
def marcar_fish(nombre: str, n: int, edicion: str = Form(...), ok: bool = Form(...),
                comentario: str = Form("")):
    p = _p(nombre)
    with p.guardia:
        e = p.leer(fish.ESTADO, {})
        if p.trabajando or e.get("lista") != edicion:
            raise HTTPException(409, "Actualiza la revisión de la voz final antes de marcar el lote.")
        final = P.Proyecto(p.dir / fish.CARPETA / edicion)
        if not any(l["n"] == n for l in final.leer("lotes.json", [])):
            raise HTTPException(404, "Ese lote no existe en la voz final.")
        final.marcar_lote(n, ok, comentario)
    return {"ok": True}


def _corte_disponible(p):
    estado = p.estado()
    if p.trabajando or ((ex := _exportes.get(p.dir.name)) and ex["hilo"].is_alive()):
        raise HTTPException(409, "Espera a que termine el trabajo actual.")
    if estado.get("paso") != "lotes" or estado.get("montaje_pendiente"):
        raise HTTPException(409, "Termina el montaje antes de revisar un corte.")


@app.get("/api/proyectos/{nombre}/cortes")
def ver_ajustes_cortes(nombre: str):
    p = _p(nombre)
    vista = p._registro("ajuste-vista.json")
    if vista.get("estado") in {"preparando", "aplicando"} and not p.trabajando:
        vista = dict(vista, estado="interrumpido", mensaje="El trabajo se interrumpió. Prepara el corte otra vez.")
    return {"vista": vista, "ajustes": p.leer("ajustes-cortes.json", {}),
            "propuestas": ajuste_cortes.propuestas(p), "ocupado": p.trabajando,
            "audio_original": p._registro("sonido/original.json"),
            "requiere_audio": (p.dir / "paquete-labs.json").is_file() or not (p.dir / "fondo.wav").is_file()}


@app.post("/api/proyectos/{nombre}/cortes/audio")
def cargar_audio_corte(nombre: str, audio: UploadFile = File(...)):
    p = _p(nombre)
    with p.guardia:
        _corte_disponible(p)
        try:
            duracion, huella = ajuste_cortes.guardar_audio(p, audio.file)
            p.escribir("sonido/original.json", {"nombre": Path((audio.filename or "Audio").replace("\\", "/")).name,
                                               "duracion": duracion, "huella": huella})
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise HTTPException(422, "Selecciona el audio limpio de la misma copia de la película.") from error
    return {"ok": True}


@app.post("/api/proyectos/{nombre}/cortes/{numero}/vista")
def previsualizar_corte(nombre: str, numero: int, datos: dict):
    p = _p(nombre)
    with p.guardia:
        _corte_disponible(p)
        if not any(f.get("id") == numero for f in p.leer("guion.json")["frases"]):
            raise HTTPException(404, "Esa frase ya no existe.")
        try:
            ajuste = ajuste_cortes.validar(datos)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        anterior = p._registro("ajuste-vista.json").get("revision")
        revision = uuid4().hex
        carpeta = p.dir / "vista-cortes" / revision
        p.escribir("ajuste-vista.json", dict(estado="preparando", numero=numero, revision=revision,
                                           ajuste=ajuste, mensaje="Preparando solo esta frase…"))
        p._parar.clear()

        def trabajo():
            try:
                firma = ajuste_cortes.firma_vista(p, numero)
                ajustes = P.ajustes()
                p.montar(vista=(numero, ajuste, carpeta))
                p.revisar_parada()
                p.escribir("ajuste-vista.json", dict(estado="lista", numero=numero, revision=revision, ajuste=ajuste,
                                                   firma=firma, tamano=ajustes["tamano"], mapache=ajustes["mostrar_mapache"],
                                                   video=f"vista-cortes/{revision}/frase_{numero:03d}.mp4"))
            except P.Cancelado:
                p.escribir("ajuste-vista.json", dict(estado="interrumpido", numero=numero, ajuste=ajuste,
                                                   mensaje="Vista detenida. Puedes prepararla otra vez."))
                shutil.rmtree(carpeta, ignore_errors=True)
            except Exception as error:
                p.escribir("ajuste-vista.json", dict(estado="error", numero=numero, ajuste=ajuste, mensaje=str(error)))
                shutil.rmtree(carpeta, ignore_errors=True)
            finally:
                p.trabajo_vista_corte = False
                if anterior:
                    shutil.rmtree(p.dir / "vista-cortes" / anterior, ignore_errors=True)
        p.trabajo_vista_corte = True
        p._hilo = threading.Thread(target=trabajo, daemon=True)
        p._hilo.start()
    return {"ok": True}


@app.post("/api/proyectos/{nombre}/cortes/{numero}/aplicar")
def aplicar_corte(nombre: str, numero: int, datos: dict):
    p = _p(nombre)
    with p.guardia:
        _corte_disponible(p)
        vista = p._registro("ajuste-vista.json")
        cfg = P.ajustes()
        if (vista.get("estado") != "lista" or vista.get("revision") != datos.get("revision")
                or vista.get("numero") != numero or vista["tamano"] != cfg["tamano"]
                or vista["mapache"] != cfg["mostrar_mapache"]):
            raise HTTPException(409, "Prepara y revisa una vista actual de esta frase antes de aplicarla.")
        p.escribir("ajuste-vista.json", dict(vista, estado="aplicando", mensaje="Aplicando el corte revisado…"))
        p._parar.clear()

        def trabajo():
            try:
                if ajuste_cortes.firma_vista(p, numero) != vista["firma"]:
                    raise ValueError("La voz o el montaje cambiaron. Prepara otra vista antes de aplicar.")
                p.revisar_parada()
                mapa = p.leer("ajustes-cortes.json", {})
                p.escribir("ajustes-cortes.json", dict(mapa, **{str(numero): vista["ajuste"]}))
                p.montar(solo={numero})
                p.escribir("ajuste-vista.json", dict(estado="aplicada", revision=vista["revision"], numero=numero,
                                                   mensaje="Corte aplicado. Revisa los lotes que cambiaron."))
            except P.Cancelado:
                p.guardar_estado(detenido=True, mensaje="En pausa. Pulsa Reanudar para terminar el montaje.")
                p.escribir("ajuste-vista.json", dict(estado="interrumpido", numero=numero, mensaje="Corte en pausa."))
            except Exception as error:
                p.escribir("ajuste-vista.json", dict(vista, estado="error", mensaje=str(error)))
                if p.estado().get("montaje_pendiente"):
                    p.guardar_estado(error=str(error), detenido=True)
        p._hilo = threading.Thread(target=trabajo, daemon=True)
        p._hilo.start()
    return {"ok": True}


@app.get("/api/proyectos/{nombre}/acabado")
def ver_acabado(nombre: str):
    p = _p(nombre)
    ex = _exportes.get(nombre)
    return dict(acabado.estado(p), ocupado=p.trabajando or bool(ex and ex["hilo"].is_alive()))


@app.post("/api/proyectos/{nombre}/acabado")
def guardar_acabado(nombre: str, datos: dict):
    p = _p(nombre)
    with p.guardia:
        _corte_disponible(p)
        try:
            p.escribir("acabado/mapa.json", acabado.validar(p, datos))
        except (OSError, ValueError) as error:
            raise HTTPException(422, str(error)) from error
    return {"ok": True}


@app.get("/api/proyectos/{nombre}/archivo/{ruta:path}")
def archivo(nombre: str, ruta: str):
    p = _p(nombre)
    destino = (p.dir / ruta).resolve()
    if p.dir.resolve() not in destino.parents or not destino.exists():
        raise HTTPException(404)
    return FileResponse(destino)


@app.get("/api/ajustes")
def ver_ajustes():
    from .cerebro import ia
    a = P.ajustes()
    a["clave_gemini"] = "••••" + a["clave_gemini"][-4:] if a["clave_gemini"] else ""
    a["modelos"] = ia.MODELOS
    return a


@app.post("/api/ajustes")
def cambiar_ajustes(clave_gemini: str = Form(""), motor_voz: str = Form("generica"), acento: str = Form("panama"),
                    mostrar_mapache: bool = Form(False)):
    nuevos = {"motor_voz": motor_voz, "acento": acento, "mostrar_mapache": mostrar_mapache}
    if clave_gemini and not clave_gemini.startswith("••••"):
        nuevos["clave_gemini"] = clave_gemini.strip()
    P.guardar_ajustes(nuevos)
    return {"ok": True}


# ---------- salud del equipo ----------
@app.get("/api/salud")
def salud():
    from .cerebro import ia
    from . import animacion
    ok_ollama = ia.disponible()
    faltan = []
    if ok_ollama:
        hay = set(ia.instalados())
        faltan = [m for k, m in ia.MODELOS.items() if k != "experto" and m not in hay and m + ":latest" not in hay]
    from . import complementos
    try:
        libre = round(shutil.disk_usage(P.DATOS).free / 1e9, 1)
    except Exception:
        libre = None
    return {"ollama": ok_ollama, "modelos_faltantes": faltan, "ffmpeg": shutil.which("ffmpeg") is not None,
            "ffprobe": shutil.which("ffprobe") is not None, "rhubarb": bool(animacion.ejecutable()),
            "complementos": complementos.estado(), "disco_libre_gb": libre,
            "descargando": _descarga["hilo"] is not None and _descarga["hilo"].is_alive(),
            "descarga": _descarga["estado"]}


@app.post("/api/complementos/instalar")
def instalar_complementos():
    from . import complementos
    if not complementos.en_segundo_plano():
        raise HTTPException(409, "Ya se está instalando.")
    return {"ok": True}


@app.post("/api/complementos/cancelar")
def cancelar_complementos():
    from . import complementos
    complementos.cancelar()
    return {"ok": True}


_descarga = {"hilo": None, "parar": threading.Event(), "estado": {}}


@app.post("/api/salud/descargar")
def descargar_modelos():
    from .cerebro import ia
    if _descarga["hilo"] is not None and _descarga["hilo"].is_alive():
        raise HTTPException(409, "Ya se están descargando.")
    _descarga["parar"].clear()

    def aviso(msg, p):
        if _descarga["parar"].is_set():
            raise P.Cancelado()
        _descarga["estado"] = {"mensaje": msg, "progreso": round(p, 2), "error": None}

    def trabajo():
        try:
            for k, m in ia.MODELOS.items():
                if k == "experto":  # este no se descarga: lo crea la app al estudiar
                    continue
                try:
                    ia.descargar_modelo(m, aviso=aviso)
                except P.Cancelado:
                    raise
                except Exception as e:
                    _descarga["estado"] = {"error": f"No se pudo descargar {m}: {e}", "progreso": 0}
                    return
            _descarga["estado"] = {"mensaje": "Modelos listos", "progreso": 100, "error": None}
        except P.Cancelado:
            _descarga["estado"] = {"mensaje": "Descarga cancelada. Lo ya bajado se conserva.", "progreso": 0,
                                   "cancelado": True}
    _descarga["hilo"] = threading.Thread(target=trabajo, daemon=True)
    _descarga["hilo"].start()
    return {"ok": True}


@app.post("/api/salud/cancelar")
def cancelar_descarga():
    _descarga["parar"].set()
    return {"ok": True}


# ---------- referencias: la app aprende de videos de otros canales ----------
def _estado_ref(**campos):
    from .cerebro import aprender
    ruta = aprender.FICHAS / "_estado.json"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    e = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    e.update(campos)
    if campos:
        archivos.guardar_json(ruta, e)
    return e


@app.get("/api/referencias")
def referencias():
    from .cerebro import aprender, cola
    fichas = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(aprender.FICHAS.glob("*/ficha.json"))]
    # también los que quedaron a medias (detenidos o con error), para poder quitarlos
    a_medias = [{"video": d.name, **_ref_meta(d.name), "puede_reanudar": _video_de(d.name) is not None}
                for d in sorted(aprender.FICHAS.glob("*")) if d.is_dir() and not (d / "ficha.json").exists()]
    estado = _estado_ref()
    estado["trabajando"] = _ref["hilo"] is not None and _ref["hilo"].is_alive()
    # se quedó a medias sin estar trabajando: la app se cerró o se pausó
    estado["interrumpido"] = (not estado["trabajando"] and not estado.get("error") and bool(a_medias)
                              and 0 < (estado.get("progreso") or 0) < 100)
    if not aprender.MANUAL.exists() or "videos_base" not in aprender.MANUAL.read_text(encoding="utf-8"):
        aprender.actualizar_manual()  # primera vez: arranca con lo estudiado de fábrica
    manual = json.loads(aprender.MANUAL.read_text(encoding="utf-8"))
    from .cerebro import conocimiento
    base = [{"archivo": f["archivo"], "cortes": f["tomas"]["cortes_por_minuto"],
             "palabras": f["narracion"]["palabras_por_minuto"]} for f in conocimiento.fichas_base()]
    return {"fichas": fichas, "a_medias": a_medias, "base": base, "manual": manual, "estado": estado, "cola": cola.estado()}


_ref = {"hilo": None, "parar": threading.Event()}
_guardia_ref = threading.Lock()
# la tarjeta de 4 GB solo aguanta un trabajo de IA a la vez: el turno se comparte (ver turno.py)


def _video_de(video_id: str):
    """Encuentra una copia propia, un video en cola o una referencia externa anterior."""
    from .cerebro import aprender, cola
    interna = aprender.DATOS / "referencias_videos"
    for v in interna.iterdir() if interna.is_dir() else ():
        if v.is_file() and aprender.ident(v) == video_id:
            return v
    ruta = _ref_meta(video_id).get("ruta")
    if ruta:
        video = Path(ruta)
        return video if video.is_file() and cola.ident(video) == video_id else None
    try:
        extras = json.loads((aprender.DATOS / "referencias_extra.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    coincidencias = set()
    for extra in extras if isinstance(extras, list) else ():
        if not isinstance(extra, str):
            continue
        try:
            for video in Path(extra).iterdir():
                if video.suffix.lower() in cola.EXTENSIONES and video.is_file() and aprender.ident(video) == video_id:
                    coincidencias.add(video.resolve())
        except OSError:
            continue
    return next(iter(coincidencias), None) if len(coincidencias) == 1 else None



def _ref_meta(video_id: str, **nuevos):
    from .cerebro import aprender
    if not video_id or Path(video_id).name != video_id or video_id in {".", ".."}:
        return {}
    ruta = aprender.FICHAS / video_id / "referencia.json"
    if not ruta.is_file():
        return {}
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if nuevos:
        datos.update(nuevos)
        archivos.guardar_json(ruta, datos)
    return datos


def _siguiente_ref():
    from .cerebro import aprender
    candidatos = []
    for ruta in aprender.FICHAS.glob("*/referencia.json"):
        meta = _ref_meta(ruta.parent.name)
        if meta.get("estado") == "en cola":
            video = _video_de(ruta.parent.name)
            if video:
                candidatos.append((meta["hora"], video))
    if candidatos:
        return min(candidatos, key=lambda c: c[0])[1]
    from .cerebro import cola
    return cola.siguiente()


REINTENTOS = 3          # veces que un trabajo largo se reintenta solo antes de pedir ayuda
ESPERA_REINTENTO_S = 60


def _con_reintentos(hacer, avisar, parar: threading.Event):
    """Corre `hacer()`. Si falla por algo pasajero (Ollama se cayó, se quedó sin memoria, internet), espera un
    minuto y lo vuelve a intentar desde donde quedó (todo lo hecho está guardado). Solo tras varios intentos
    muestra el error. Se puede pausar mientras espera."""
    import time
    for intento in range(REINTENTOS):
        try:
            return hacer()
        except P.Cancelado:
            raise
        except Exception as e:
            if intento == REINTENTOS - 1:
                raise
            print(f"[aviso] reintento {intento + 2}: {e}", flush=True)
            for falta in range(ESPERA_REINTENTO_S, 0, -1):
                if parar.is_set():
                    raise P.Cancelado()
                avisar(f"Algo falló ({str(e)[:160]}). Lo reintento solo en {falta} s, desde donde quedó "
                       f"(intento {intento + 2} de {REINTENTOS}).")
                time.sleep(1)


def _empezar_estudio(destino, video_id=None) -> None:
    from .cerebro import aprender, cola
    _ref["parar"].clear()
    _estado_ref(video_id=video_id or (cola.ident(destino) if cola.en_cola(destino) else aprender.ident(destino)),
                pausado=False)

    def aviso(m, p):
        if _ref["parar"].is_set():
            raise P.Cancelado()
        _estado_ref(mensaje=m, progreso=round(p, 2))

    def esperando():
        if _ref["parar"].is_set():
            raise P.Cancelado()
        _estado_ref(mensaje="Esperando su turno (la IA está ocupada con otra tarea)…")

    def trabajo():
        actual = destino
        siguiente_id = video_id
        while actual:
            de_carpeta = cola.en_cola(actual) or bool(siguiente_id and siguiente_id.startswith("carpeta-"))
            ident = siguiente_id or (cola.ident(actual) if de_carpeta else aprender.ident(actual))
            if de_carpeta:
                archivos.guardar_json(aprender.FICHAS / ident / "referencia.json",
                                      {"archivo": actual.name, "foco": "todo", "estado": "analizando", "ruta": str(actual)})
            meta = _ref_meta(ident, estado="analizando")
            titulo = meta.get("archivo", actual.name)

            def hacer():
                with turno(revisar=esperando):
                    if _ref["parar"].is_set():
                        raise P.Cancelado()
                    _estado_ref(mensaje="Empezando")
                    if de_carpeta:
                        aprender.aprender(actual, aviso=aviso, video_id=ident)
                    else:
                        aprender.aprender(actual, aviso=aviso)

            try:
                _estado_ref(video=titulo, video_id=ident, error=None, detalle=None,
                            mensaje="Empezando", pausado=False, progreso=0)
                _con_reintentos(hacer, lambda m: _estado_ref(mensaje=m), _ref["parar"])
                _ref_meta(ident, estado="para revisar")
                _estado_ref(mensaje=f"Análisis completo: {titulo}", progreso=100)
                if de_carpeta:
                    cola.terminado(actual)
                try:
                    if de_carpeta:
                        cola.limpiar_audio(actual, video_id=ident)
                except OSError as error:
                    print(f"No se pudo limpiar el audio temporal: {error}", flush=True)
                if not meta and not _cerrando.is_set():
                    _repasar()
            except P.Cancelado:
                _ref_meta(ident, estado="en pausa")
                _estado_ref(mensaje=f"En pausa: {titulo}. Pulsa «Reanudar» para continuar.", pausado=True)
                return
            except Exception as e:
                import traceback
                _ref_meta(ident, estado="error", error=str(e))
                _estado_ref(error=str(e), detalle=traceback.format_exc()[-1500:])
                if de_carpeta and cola.en_cola(actual):
                    cola.fallido(actual, str(e))
            with _guardia_ref:
                actual = None if _ref["parar"].is_set() or _cerrando.is_set() else _siguiente_ref()
                siguiente_id = None
                if actual is None:
                    _ref["hilo"] = None
    _ref["hilo"] = threading.Thread(target=trabajo, daemon=True)
    _ref["hilo"].start()


@app.post("/api/referencias/reanudar/{video_id}")
def reanudar_referencia(video_id: str):
    with _guardia_ref:
        if _ref["hilo"] is not None and _ref["hilo"].is_alive():
            raise HTTPException(409, "Ya está estudiando otro video; espera o pausa ese primero.")
        v = _video_de(video_id)
        if v is None:
            raise HTTPException(404, "No encontré el video original. Comprueba que sigue en la carpeta.")
        _empezar_estudio(v, video_id)
    return {"ok": True}


def _arrancar_cola():
    if not _cerrando.is_set() and not (_ref["hilo"] and _ref["hilo"].is_alive()):
        siguiente = _siguiente_ref()
        if siguiente:
            _empezar_estudio(siguiente)


@app.post("/api/referencias/carpeta")
def agregar_carpeta_referencias(carpeta: str = Form(...)):
    from .cerebro import cola
    if not carpeta.strip():
        raise HTTPException(422, "Escribe la carpeta de los videos.")
    with _guardia_ref:
        try:
            resumen = cola.agregar_carpeta(Path(carpeta.strip()))
        except OSError as error:
            raise HTTPException(422, str(error)) from error
        _arrancar_cola()
    return resumen


@app.post("/api/referencias/cola/reanudar")
def reanudar_cola():
    with _guardia_ref:
        _arrancar_cola()
    return {"ok": True}


@app.post("/api/referencias/cola/reintentar")
def reintentar_cola():
    from .cerebro import cola
    with _guardia_ref:
        n = cola.reintentar_fallidos()
        _arrancar_cola()
    return {"reintentados": n}


@app.post("/api/referencias/cola/cancelar")
def cancelar_cola():
    from .cerebro import cola
    with _guardia_ref:
        cola.vaciar()
        if str(_estado_ref().get("video_id", "")).startswith("carpeta-"):
            _ref["parar"].set()
    return {"ok": True}



@app.get("/api/referencias/{video_id}/informe")
def informe_referencia(video_id: str):
    """Todo lo que aprendió de un video, con ejemplos, para mostrarlo en la ventana."""
    from .cerebro import aprender, memoria
    carpeta = (aprender.FICHAS / video_id).resolve()
    if aprender.FICHAS.resolve() not in carpeta.parents or not (carpeta / "ficha.json").exists():
        raise HTTPException(404)

    def leer(nombre, defecto=None):
        r = carpeta / nombre
        return json.loads(r.read_text(encoding="utf-8")) if r.exists() else defecto
    ficha = leer("ficha.json")
    texto = leer("texto.json", {})
    narr = leer("narracion.json", {})
    try:
        ejemplos = memoria.de_video(video_id, 40)
    except Exception:
        ejemplos = []
    return {"ficha": ficha,
            "textos": [e for e in texto.get("elementos", []) if e["tipo"] not in ("marca",)][:80],
            "momentos": [m for v in narr.get("ventanas", []) for m in v.get("momentos", [])][:60],
            "gancho": narr.get("gancho"),
            "tonos": [v.get("tono") for v in narr.get("ventanas", []) if v.get("tono")][:20],
            "memoria": ejemplos, "propuestas": leer("propuestas.json", [])}


@app.post("/api/referencias/{video_id}/tecnicas/{numero}")
def decidir_tecnica(video_id: str, numero: int, accion: str = Form(...)):
    from .cerebro import aprender
    carpeta = (aprender.FICHAS / video_id).resolve()
    propuestas = carpeta / "propuestas.json"
    if carpeta.parent != aprender.FICHAS.resolve() or not propuestas.is_file():
        raise HTTPException(404, "No se encontró el análisis de esa referencia.")
    if accion not in {"usar", "descartar", "pendiente"}:
        raise HTTPException(422, "Elige Usar o Descartar.")
    with _guardia_ref:
        filas = json.loads(propuestas.read_text(encoding="utf-8"))
        fila = next((f for f in filas if f["id"] == numero), None)
        if not fila:
            raise HTTPException(404, "No se encontró esa técnica.")
        fila["estado"] = accion
        archivos.guardar_json(propuestas, filas)
        aprender.actualizar_manual()
    return fila


@app.post("/api/referencias/pausar")
@app.post("/api/referencias/detener")
def detener_referencia():
    if _ref["hilo"] is not None and _ref["hilo"].is_alive():
        _ref["parar"].set()
        _estado_ref(mensaje="Pausando… (termina el paso que está haciendo y se guarda)")
    return {"ok": True}


@app.delete("/api/referencias/{video_id}")
def quitar_referencia(video_id: str):
    """Olvida un video de referencia: su ficha, su copia y lo que dejó en la memoria."""
    from .cerebro import aprender, memoria
    if _ref["hilo"] is not None and _ref["hilo"].is_alive() and _estado_ref().get("video_id") == video_id:
        raise HTTPException(409, "Ese video se está estudiando ahora; deténlo primero.")
    carpeta = (aprender.FICHAS / video_id).resolve()
    if aprender.FICHAS.resolve() not in carpeta.parents:
        raise HTTPException(400)
    shutil.rmtree(carpeta, ignore_errors=True)
    for v in (aprender.DATOS / "referencias_videos").glob("*"):
        if aprender.ident(v) == video_id:
            v.unlink(missing_ok=True)
    try:
        memoria.borrar_video(video_id)
    except Exception:
        pass
    aprender.actualizar_manual()
    _estado_ref(mensaje=f"Se quitó {video_id}", error=None, progreso=0)
    return {"ok": True}


@app.post("/api/referencias")
def nueva_referencia(video: UploadFile = File(...), foco: str = Form("todo")):
    from .cerebro import aprender, reglas_referencia
    from time import time_ns
    if foco not in reglas_referencia.FOCOS:
        raise HTTPException(422, "El área de estudio no es válida.")
    id_ = uuid4().hex
    destino = aprender.DATOS / "referencias_videos" / (id_ + ".mp4")
    destino.parent.mkdir(parents=True, exist_ok=True)
    with archivos.temporal(destino) as parcial:
        with parcial.open("wb") as f:
            shutil.copyfileobj(video.file, f)
        try:
            archivos.duracion_pista(archivos.medios(parcial), "video")
        except Exception as error:
            raise HTTPException(422, "El MP4 de referencia no se puede leer.") from error
    with _guardia_ref:
        archivos.guardar_json(aprender.FICHAS / id_ / "referencia.json",
                              {"archivo": _nombre_subida(video), "foco": foco, "estado": "en cola", "hora": time_ns()})
        if not _ref["hilo"] or not _ref["hilo"].is_alive():
            _empezar_estudio(_siguiente_ref())
    return {"ok": True, "id": id_}


# ---------- estudio: la IA estudia todo lo que sabe, se examina y crea su modelo propio ----------
_est = {"hilo": None, "parar": threading.Event()}


_importacion = {"hilo": None, "parar": threading.Event(), "carpeta": None, "progreso": 0}
_guardia_importacion = threading.Lock()


def _importacion_activa():
    return bool(_importacion["hilo"] and _importacion["hilo"].is_alive())


@app.get("/api/conocimiento/importar")
def ver_importacion():
    return {k: v for k, v in _importacion.items() if k not in {"hilo", "parar"}} | {"trabajando": _importacion_activa()}


@app.post("/api/conocimiento/importar")
def iniciar_importacion(carpeta: str = Form(...)):
    from .cerebro import analisis_previos
    ruta = Path(carpeta.strip()).resolve()
    try:
        if not carpeta.strip() or not analisis_previos.carpetas(ruta):
            raise ValueError("En esa carpeta no hay análisis con transcripción.")
    except (OSError, ValueError) as error:
        raise HTTPException(422, str(error)) from error
    with _guardia_importacion:
        if _importacion_activa():
            raise HTTPException(409, "Ya se está importando otra carpeta.")
        _importacion["parar"].clear()
        _importacion.update(carpeta=str(ruta), progreso=0, mensaje="Esperando su turno…", error=None, pausado=False,
                            cancelado=False, resultado=None)

        def aviso(m, p):
            if _importacion["parar"].is_set():
                raise P.Cancelado()
            _importacion.update(mensaje=m, progreso=round(p, 2))

        def trabajar():
            try:
                with turno(revisar=lambda: aviso("Esperando su turno…", 0)):
                    aviso("Leyendo los análisis…", 0)
                    resultado = analisis_previos.importar(ruta, aviso)
                _importacion.update(resultado=resultado, progreso=100, mensaje="Análisis importados")
            except P.Cancelado:
                cancelada = _importacion["cancelado"]
                _importacion.update(pausado=not cancelada,
                                    mensaje="Importación cancelada." if cancelada else "Importación en pausa.")
            except Exception as error:
                _importacion.update(error=str(error), mensaje="No se pudo terminar la importación.")

        hilo = threading.Thread(target=trabajar, daemon=True)
        _importacion["hilo"] = hilo
        hilo.start()
    return {"ok": True}


@app.post("/api/conocimiento/importar/pausar")
@app.post("/api/conocimiento/importar/cancelar")
def parar_importacion(request: Request):
    with _guardia_importacion:
        if _importacion_activa():
            _importacion["cancelado"] = request.url.path.endswith("/cancelar")
            _importacion["parar"].set()
    return {"ok": True}


def _repasar(forzar: bool = False) -> None:
    from .cerebro import estudio
    if _cerrando.is_set() or (_est["hilo"] is not None and _est["hilo"].is_alive()):
        return

    _est["parar"].clear()

    def aviso(m, p):
        if _est["parar"].is_set():
            raise P.Cancelado()

    def trabajo():
        def hacer():
            with turno(revisar=lambda: aviso("", 0)):
                aviso("", 0)
                estudio.estudiar(aviso=aviso, forzar=forzar)
        try:
            _con_reintentos(hacer, lambda m: estudio._estado(mensaje=m, error=None), _est["parar"])
        except P.Cancelado:
            estudio._estado(trabajando=False, mensaje="Estudio en pausa. Lo leído está guardado; «Reanudar» sigue.",
                            pausado=True)
        except Exception:
            pass  # el error queda en el estado del estudio
    _est["hilo"] = threading.Thread(target=trabajo, daemon=True)
    _est["hilo"].start()


@app.get("/api/estudio")
def ver_estudio():
    from .cerebro import estudio
    e = estudio.estado()
    persistido = e.get("trabajando")
    e["trabajando"] = _est["hilo"] is not None and _est["hilo"].is_alive()
    if not e["trabajando"] and (persistido or e.get("interrumpido")):
        e.update(pausado=True, mensaje="El estudio se interrumpió. Pulsa «Reanudar» para continuar.")
    if e.get("trabajando") and _turno.locked() and e.get("progreso", 0) <= 1:
        e["mensaje"] = "Esperando su turno…"
    return e


@app.post("/api/estudio")
def hacer_estudio():
    from .cerebro import ia
    if not ia.disponible():
        raise HTTPException(409, "Ollama no está abierto.")
    _repasar(forzar=True)
    return {"ok": True}


@app.post("/api/estudio/pausar")
def pausar_estudio():
    _est["parar"].set()
    return {"ok": True}


@app.post("/api/estudio/reanudar")
def reanudar_estudio():
    from .cerebro import estudio
    estudio._estado(pausado=False, interrumpido=False)
    _repasar(forzar=True)
    return {"ok": True}


@app.post("/api/preguntar")
def preguntar(pregunta: str = Form(...)):
    """Preguntarle al editor experto (responde con lo que estudió y lo que tiene en la memoria)."""
    from .cerebro import estudio, ia
    if not ia.disponible():
        raise HTTPException(409, "Ollama no está abierto.")
    if not _turno.acquire(timeout=5):
        raise HTTPException(409, "La IA está ocupada estudiando; pregúntale cuando termine o pausa el estudio.")
    try:
        return {"respuesta": estudio.sugerir(pregunta[:800])}
    finally:
        _turno.release()


# ---------- el personaje: estudia los clips de cómo debe hablar el mapache ----------
_pj = {"hilo": None, "parar": threading.Event(), "perfil_hilo": None}


def _estado_pj(**campos) -> dict:
    """El estado del personaje se guarda en disco: si la app se cierra, se puede reintentar al volver."""
    from .cerebro import personaje
    ruta = personaje.CARPETA / "_estado.json"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    try:
        e = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    except Exception:
        e = {}
    if campos:
        e.update(campos)
        ruta.write_text(json.dumps(e, ensure_ascii=False), encoding="utf-8")
    return e


def _pj_trabajando() -> bool:
    return any(h is not None and h.is_alive() for h in (_pj["hilo"], _pj["perfil_hilo"]))


@app.get("/api/personaje")
def ver_personaje():
    from .cerebro import personaje
    clips = []
    for c in sorted(personaje.CARPETA.glob("*/lineas.json")):
        d = json.loads(c.read_text(encoding="utf-8"))
        clips.append({"video": d["video"], "archivo": d["archivo"], "rol": d["rol"], "frases": len(d["lineas"]),
                      "lineas": [{k: x.get(k) for k in ("inicio", "hablante", "texto", "registro", "recursos",
                                                         "insultos", "por_que_da_risa", "tono_hz", "sobresale_db",
                                                         "palabras_s", "entonacion")} for x in d["lineas"]]})
    e = dict(_estado_pj(), trabajando=_pj_trabajando())
    archivo = e.get("archivo")
    e["puede_reintentar"] = (not e["trabajando"] and bool(archivo) and (e.get("error") or e.get("pausado")
                             or (0 < (e.get("progreso") or 0) < 100))
                             and _clip_para_reanudar(e).is_file())
    return {"perfil": personaje.perfil(), "clips": clips, "estado": e}


def personaje_videos() -> Path:
    from .cerebro import aprender
    return aprender.DATOS / "personaje_videos"


def _empezar_personaje(destino: Path, rol: str) -> None:
    from .cerebro import personaje
    _pj["parar"].clear()

    def aviso(m, p):
        if _pj["parar"].is_set():
            raise P.Cancelado()
        _estado_pj(mensaje=m, progreso=round(p, 2))

    def esperando():
        if _pj["parar"].is_set():
            raise P.Cancelado()
        _estado_pj(mensaje="Esperando su turno (la IA está ocupada con otra tarea)…")

    def hacer():
        with turno(revisar=esperando):
            personaje.estudiar_clip(destino, rol, aviso)
            personaje.armar_perfil(aviso)

    def trabajo():
        try:
            _estado_pj(archivo=destino.name, ruta=str(destino) if destino.parent != personaje_videos() else None,
                       rol=rol, error=None, detalle=None, pausado=False,
                       mensaje="Empezando", progreso=1)
            _con_reintentos(hacer, lambda m: _estado_pj(mensaje=m), _pj["parar"])
            _estado_pj(mensaje=f"Personaje actualizado con {destino.name}. Ahora repasa lo nuevo.", progreso=100)
            _repasar()
        except P.Cancelado:
            _estado_pj(mensaje=f"En pausa: {destino.name}. Pulsa «Reanudar» para seguir.", pausado=True)
        except Exception as e:
            import traceback
            _estado_pj(error=str(e), detalle=traceback.format_exc()[-1500:])
    _pj["hilo"] = threading.Thread(target=trabajo, daemon=True)
    _pj["hilo"].start()


@app.post("/api/personaje")
async def nuevo_clip_personaje(video: UploadFile = File(...), rol: str = Form("todo")):
    if _pj_trabajando():
        raise HTTPException(409, "Ya está estudiando un clip del personaje; espera o pausa ese primero.")
    if rol not in ("calma", "rabia", "todo"):
        rol = "todo"
    destino = personaje_videos() / Path(video.filename).name
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("wb") as f:
        shutil.copyfileobj(video.file, f)
    _empezar_personaje(destino, rol)
    return {"ok": True}


@app.post("/api/personaje/ruta")
def nuevo_clip_personaje_ruta(ruta: str = Form(...), rol: str = Form("todo")):
    from .cerebro import cola
    if _pj_trabajando():
        raise HTTPException(409, "Ya está estudiando un clip del personaje.")
    video = Path(ruta).resolve()
    if not video.is_file() or video.suffix.lower() not in cola.EXTENSIONES or rol not in {"calma", "rabia", "todo"}:
        raise HTTPException(422, "Selecciona un video válido y su modo de actuación.")
    _empezar_personaje(video, rol)
    return {"ok": True}


def _clip_para_reanudar(e):
    return Path(e["ruta"]) if e.get("ruta") else personaje_videos() / Path(e.get("archivo") or "").name


@app.post("/api/personaje/pausar")
def pausar_personaje():
    if _pj["hilo"] is not None and _pj["hilo"].is_alive():
        _pj["parar"].set()
        _estado_pj(mensaje="Pausando… (termina el paso que está haciendo y se guarda)")
    return {"ok": True}


@app.post("/api/personaje/reintentar")
def reintentar_personaje():
    if _pj_trabajando():
        raise HTTPException(409, "Ya está trabajando.")
    e = _estado_pj()
    destino = _clip_para_reanudar(e)
    if not e.get("archivo") or not destino.exists():
        raise HTTPException(404, "No encontré el clip; vuelve a soltarlo en la caja.")
    _empezar_personaje(destino, e.get("rol") or "todo")
    return {"ok": True}


def _rehacer_perfil() -> None:
    """Rehace la personalidad en segundo plano (espera su turno sin bloquear la ventana)."""
    from .cerebro import personaje

    def trabajo():
        try:
            if any(personaje.CARPETA.glob("*/lineas.json")):
                _estado_pj(mensaje="Rehaciendo la personalidad sin ese clip…", progreso=90, error=None)
                with turno():
                    personaje.armar_perfil()
                _estado_pj(mensaje="Personalidad actualizada.", progreso=100)
            else:
                if not (personaje.perfil() or {}).get("editado_a_mano"):
                    personaje.PERFIL.unlink(missing_ok=True)
                _estado_pj(mensaje="", progreso=0, archivo=None, error=None)
            _repasar()
        except Exception as e:
            _estado_pj(error=f"No se pudo rehacer la personalidad: {e}")
    _pj["perfil_hilo"] = threading.Thread(target=trabajo, daemon=True)
    _pj["perfil_hilo"].start()


@app.delete("/api/personaje/{video_id}")
def quitar_clip_personaje(video_id: str):
    from .cerebro import personaje
    if _pj_trabajando():
        raise HTTPException(409, "Está estudiando un clip; páusalo o espera a que termine.")
    personaje.quitar(video_id)
    _rehacer_perfil()
    return {"ok": True}


def _al_arrancar() -> None:
    """Al abrir la app: si el conocimiento cambió (actualización nueva, videos o personaje), lo vuelve a estudiar."""
    import time
    from .cerebro import estudio, ia
    for _ in range(60):  # espera a que Ollama esté abierto (hasta 5 minutos)
        if ia.disponible():
            break
        time.sleep(5)
    antiguo = estudio._estado()
    interrumpido = bool(antiguo.get("trabajando")) and not (_est["hilo"] and _est["hilo"].is_alive())
    if interrumpido:
        estudio._estado(trabajando=False, interrumpido=True, mensaje="El estudio se interrumpió al cerrar la app.")
    if not ia.disponible():
        return
    _reanudar_tras_actualizar()
    with _guardia_ref:
        guardado = _estado_ref()
        previo = guardado.get("video_id")
        if (not (_ref["hilo"] and _ref["hilo"].is_alive()) and previo
                and _ref_meta(previo).get("estado") == "analizando"):
            v = _video_de(previo)
            if v is not None:
                _empezar_estudio(v, previo)
        elif not guardado.get("pausado"):
            _arrancar_cola()
    try:
        hay = set(ia.instalados())
        requeridos = (ia.MODELOS[k] for k in ("rapido", "embeddings"))
        if any(m not in hay and m + ":latest" not in hay for m in requeridos):
            return  # el examen no necesita el modelo de imagen ni el de redacción
        if interrumpido or estudio._estado().get("interrumpido") or (
            not estudio._estado().get("pausado") and not estudio.estado().get("al_dia")
        ):
            _repasar(forzar=interrumpido or bool(estudio._estado().get("interrumpido")))
    except Exception:
        pass


# ---------- actualizaciones ----------
@app.get("/api/actualizacion")
def ver_actualizacion():
    from . import actualizar
    return actualizar.buscar() | {"estado": actualizar.estado}


REANUDAR = P.DATOS / "reanudar_al_abrir.json"


def _trabajos() -> dict:
    """Lo que está trabajando ahora mismo."""
    return {"referencia": _estado_ref().get("video_id") if _ref["hilo"] is not None and _ref["hilo"].is_alive() else None,
            "estudio": _est["hilo"] is not None and _est["hilo"].is_alive(),
            "personaje": _pj["hilo"] is not None and _pj["hilo"].is_alive(),
            "proyectos": [n for n, p in _abiertos.items() if p.trabajando],
            "proyectos_fish": [n for n, p in _abiertos.items() if p.trabajando and p.trabajo_fish],
            "vistas_cortes": [n for n, p in _abiertos.items() if p.trabajando and p.trabajo_vista_corte],
            "exportando": [n for n, x in _exportes.items() if x["hilo"].is_alive()],
            "descarga": _descarga["hilo"] is not None and _descarga["hilo"].is_alive(),
            "importacion": _importacion["carpeta"] if _importacion_activa() else None}


def _hay_trabajo(t: dict) -> bool:
    return any(bool(v) for v in t.values())


def _pausar_todo() -> dict:
    t = _trabajos()
    if t["referencia"]:
        _ref["parar"].set()
    if t["estudio"]:
        _est["parar"].set()
    if t["personaje"]:
        _pj["parar"].set()
    for n in t["proyectos"]:
        _abiertos[n].detener()
    for n in t["exportando"]:
        _exportes[n]["parar"].set()
    if t["descarga"]:
        _descarga["parar"].set()
    if t["importacion"]:
        _importacion["parar"].set()
    return t


def _reanudar_tras_actualizar() -> None:
    """Si la app se cerró para actualizarse, retoma lo que estaba haciendo."""
    if not REANUDAR.exists():
        return
    try:
        t = json.loads(REANUDAR.read_text(encoding="utf-8"))
    except Exception:
        t = {}
    try:
        for n in t.get("proyectos") or []:
            if (P.PROYECTOS / n).is_dir() and n not in (t.get("vistas_cortes") or []):
                pr = _p(n)
                if n in (t.get("proyectos_fish") or []):
                    if pr.leer(fish.ESTADO, {}).get("pendiente"):
                        fish.iniciar(pr)
                else:
                    pr.guardar_estado(error=None, detenido=False)
                    pr.correr_todo()
        if t.get("referencia"):
            v = _video_de(t["referencia"])
            if v is not None:
                with _guardia_ref:
                    _empezar_estudio(v, t["referencia"])
        if t.get("personaje"):
            e = _estado_pj()
            destino = _clip_para_reanudar(e)
            if e.get("archivo") and destino.exists():
                _empezar_personaje(destino, e.get("rol") or "todo")
        if t.get("estudio"):
            from .cerebro import estudio
            estudio._estado(pausado=False)
            _repasar(forzar=True)
        if t.get("descarga"):
            descargar_modelos()
        for n, opciones in (t.get("exportaciones") or {}).items():
            if (P.PROYECTOS / n).is_dir():
                exportar(n, opciones["formato"], opciones["partes"], opciones.get("grafico", ""))
        if t.get("importacion"):
            iniciar_importacion(t["importacion"])
        REANUDAR.unlink(missing_ok=True)
    except Exception as e:
        print(f"[error] al reanudar tras actualizar: {e}", flush=True)


_act = {"hilo": None, "cancelar": threading.Event()}


@app.post("/api/actualizacion")
def hacer_actualizacion(pausar: bool = Form(False)):
    """Actualiza. Si hay trabajos en marcha y `pausar` es verdadero, los pausa, actualiza y al reabrir los retoma."""
    from . import actualizar
    if _act["hilo"] is not None and _act["hilo"].is_alive():
        raise HTTPException(409, "Ya se está actualizando.")
    info = actualizar.buscar()
    if info.get("error"):
        raise HTTPException(409, f"No se pudo revisar si hay versión nueva: {info['error']}")
    if not info.get("hay") or not info.get("rapida") or not info.get("app_zip"):
        raise HTTPException(409, "Esta versión necesita el instalador completo.")
    t = _trabajos()
    if _hay_trabajo(t) and not pausar:
        raise HTTPException(409, "ocupado")
    _act["cancelar"].clear()
    actualizar.estado.update(mensaje="Preparando…", progreso=1, error=None, listo=False, cancelado=False)

    def trabajo():
        import time
        if _hay_trabajo(t):
            REANUDAR.write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
            _pausar_todo()
            inicio = time.time()
            while _hay_trabajo(_trabajos()):
                if _act["cancelar"].is_set():
                    REANUDAR.unlink(missing_ok=True)
                    actualizar.estado.update(mensaje="Actualización cancelada. Lo pausado sigue en pausa: "
                                                     "pulsa «Reanudar» donde quieras.", progreso=0, cancelado=True)
                    return
                espera = int(time.time() - inicio)
                actualizar.estado.update(mensaje=f"Pausando lo que estaba trabajando (termina el paso en curso y se "
                                                 f"guarda)… {espera} s", progreso=5)
                time.sleep(1)
        if _act["cancelar"].is_set():
            REANUDAR.unlink(missing_ok=True)
            actualizar.estado.update(mensaje="Actualización cancelada.", progreso=0, cancelado=True)
            return
        actualizar.aplicar(info["app_zip"], esperar=True)
        if actualizar.estado.get("error"):
            REANUDAR.unlink(missing_ok=True)  # no se actualizó: lo pausado queda para reanudar a mano
    _act["hilo"] = threading.Thread(target=trabajo, daemon=True)
    _act["hilo"].start()
    return {"ok": True, "pausando": _hay_trabajo(t)}


@app.post("/api/actualizacion/cancelar")
def cancelar_actualizacion():
    _act["cancelar"].set()
    return {"ok": True}


@app.post("/api/salir")
def cerrar_app():
    if _servidor is None:
        raise HTTPException(503, "El cierre está disponible al abrir la app normalmente.")
    with _guardia_cierre:
        if _cerrando.is_set():
            return {"ok": True}
        if _act["hilo"] and _act["hilo"].is_alive():
            raise HTTPException(409, "Espera a que termine la actualización.")
        t = _trabajos()
        t["exportaciones"] = {n: {k: _exportes[n]["estado"][k] for k in ("formato", "partes", "grafico")}
                             for n in t["exportando"]}
        if _hay_trabajo(t):
            archivos.guardar_json(REANUDAR, t)
        _cerrando.set()
        _pausar_todo()

        def apagar():
            import time
            time.sleep(0.5)  # permite que el navegador reciba la respuesta
            while _hay_trabajo(_trabajos()):
                time.sleep(0.5)
            _servidor.should_exit = True

        threading.Thread(target=apagar, daemon=True).start()
    return {"ok": True}


@app.get("/api/salir")
def estado_cierre():
    return {"cerrando": _cerrando.is_set(), "trabajos": _trabajos()}


@app.post("/api/pausar_todo")
def pausar_todo():
    return {"pausando": _pausar_todo()}


@app.get("/api/trabajos")
def ver_trabajos():
    return _trabajos()


# ---------- ayuda: diagnóstico para encontrar fallas ----------
@app.get("/api/diagnostico")
def diagnostico():
    """Un informe en texto con todo lo que sirve para encontrar una falla. Se copia y se pega en el chat."""
    import platform
    from . import actualizar, complementos
    partes = [f"Resumen Editor {actualizar.version_local()} · {platform.platform()} · Python {platform.python_version()}"]
    try:
        partes.append("Salud: " + json.dumps(salud(), ensure_ascii=False))
    except Exception as e:
        partes.append(f"Salud: no se pudo leer ({e})")
    partes.append("Trabajando: " + json.dumps(_trabajos(), ensure_ascii=False))
    try:
        partes.append("Videos de referencia: " + json.dumps(_estado_ref(), ensure_ascii=False)[:2500])
    except Exception:
        pass
    try:
        from .cerebro import estudio
        e = {k: v for k, v in estudio.estado().items() if k != "examen"}
        partes.append("Estudio: " + json.dumps(e, ensure_ascii=False)[:1500])
    except Exception:
        pass
    partes.append("Personaje: " + json.dumps(_estado_pj(), ensure_ascii=False)[:2500])
    for pr in P.listar():
        if pr.get("error"):
            partes.append(f"Proyecto {pr['nombre']}: {pr.get('error')}\n{(pr.get('detalle') or '')[-1200:]}")
    for n, x in _exportes.items():
        if x["estado"].get("error"):
            partes.append(f"Exportar {n}: {x['estado']['error']}")
    partes.append("Actualización: " + json.dumps(actualizar.estado, ensure_ascii=False))
    for nombre in ("registro.txt", "complementos_pip.log"):
        ruta = P.DATOS / nombre
        if ruta.exists():
            lineas = ruta.read_text(encoding="utf-8", errors="replace").splitlines()[-60:]
            partes.append(f"--- últimas líneas de {nombre} ---\n" + "\n".join(lineas))
    return {"texto": "\n\n".join(partes)}


@app.post("/api/abrir_carpeta")
def abrir_carpeta():
    """Abre en el Explorador la carpeta donde la app guarda todo."""
    import os
    if os.name != "nt":
        raise HTTPException(409, "Solo funciona en Windows.")
    os.startfile(str(P.DATOS))  # noqa: S606
    return {"ok": True}


@app.get("/api/actualizacion/estado")
def estado_actualizacion():
    from . import actualizar
    return actualizar.estado


@app.get("/api/version")
def version():
    from . import actualizar
    return {"version": actualizar.version_local()}


def abrir(puerto: int = 8765, ventana: bool = True) -> None:
    import uvicorn
    global _servidor
    from . import complementos
    complementos.en_segundo_plano()  # herramientas nuevas de esta versión
    threading.Thread(target=_al_arrancar, daemon=True).start()
    if ventana:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{puerto}")).start()
    _servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=puerto, log_level="warning"))
    _servidor.run()


if __name__ == "__main__":
    abrir()
