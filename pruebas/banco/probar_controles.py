"""Prueba de los controles nuevos con funciones falsas (sin IA ni FFmpeg)."""
import json, os, sys, time, threading, faulthandler
faulthandler.dump_traceback_later(240, exit=True)  # si algo se cuelga, muestra dónde
from pathlib import Path
raiz = Path(sys.argv[1]); sys.path.insert(0, str(raiz))
os.environ["RESUMEN_EDITOR_DATOS"] = sys.argv[2]
from fastapi.testclient import TestClient
import resumen_editor.servidor as S
import resumen_editor.proyecto as P
from resumen_editor.cerebro import personaje, estudio, ia, aprender
from resumen_editor import actualizar

fallos = []
def ok(c, m):
    print(("ok   " if c else "FALLA ") + m, flush=True)
    if not c: fallos.append(m)
def esperar(f, t=20):
    fin = time.time() + t
    while time.time() < fin:
        if f(): return True
        time.sleep(0.2)
    return False

c = TestClient(S.app)
ia.disponible = lambda: True
ia.instalados = lambda: list(ia.MODELOS.values())

# --- personaje: pausar y reintentar ---
llamadas = []
def clip_falso(video, rol, aviso):
    llamadas.append(rol)
    for i in range(40):
        aviso(f"paso {i}", 5 + i); time.sleep(0.1)
    (personaje.CARPETA / "x").mkdir(parents=True, exist_ok=True)
    (personaje.CARPETA / "x" / "lineas.json").write_text(json.dumps({"video":"x","archivo":video.name,"rol":rol,"lineas":[]}))
personaje.estudiar_clip = clip_falso
personaje.armar_perfil = lambda aviso=None: None
S._repasar = lambda forzar=False: None
r = c.post("/api/personaje", files={"video": ("rata.mp4", b"123")}, data={"rol": "rabia"})
ok(r.status_code == 200, "personaje empieza")
esperar(lambda: (c.get("/api/personaje").json()["estado"].get("progreso") or 0) > 8)
ok(c.post("/api/personaje/pausar").status_code == 200, "personaje: pausar responde")
ok(esperar(lambda: not c.get("/api/personaje").json()["estado"]["trabajando"]), "personaje: se detiene")
e = c.get("/api/personaje").json()["estado"]
ok(e.get("pausado") and e.get("puede_reintentar"), f"personaje: queda en pausa con reintentar ({e})")
ok(c.post("/api/personaje/reintentar").status_code == 200, "personaje: reintentar responde")
ok(esperar(lambda: c.get("/api/personaje").json()["estado"].get("progreso") == 100), "personaje: termina tras reintentar")
ok(llamadas == ["rabia", "rabia"], "personaje: reintenta con el mismo rol")

# --- quitar clip no bloquea aunque la IA esté ocupada ---
esperar(lambda: not S._pj_trabajando())
S._turno.acquire()
t0 = time.time(); r = c.delete("/api/personaje/x")
if r.status_code == 409:  # el hilo anterior estaba cerrando justo en ese instante
    time.sleep(0.5); t0 = time.time(); r = c.delete("/api/personaje/x")
ok(r.status_code == 200 and time.time() - t0 < 3, "quitar clip responde al instante con la IA ocupada")
S._turno.release()
esperar(lambda: not S._pj_trabajando())

# --- turno: un proyecto espera y se puede pausar mientras espera ---
pr = P.Proyecto.crear(Path(sys.argv[3]), "proy1")
nombre_proyecto = pr.dir.name
ruta_proyecto = f"/api/proyectos/{nombre_proyecto}"
S._abiertos[nombre_proyecto] = pr
pr.entender = lambda: (_ for _ in ()).throw(RuntimeError("no debía entrar"))
S._turno.acquire()
c.post(ruta_proyecto + "/continuar")
ok(esperar(lambda: "turno" in (c.get(ruta_proyecto).json()["estado"].get("mensaje") or "")), "proyecto: avisa que espera su turno")
c.post(ruta_proyecto + "/detener")
ok(esperar(lambda: not pr.trabajando), "proyecto: se pausa mientras espera")
ok(c.get(ruta_proyecto).json()["estado"].get("detenido"), "proyecto: queda en pausa")
S._turno.release()

# --- exportar con avance y cancelar ---
def exportar_falso(formato, partes, aviso=None, parar=None):
    for i in range(100):
        if parar.is_set(): raise P.Cancelado()
        aviso("Exportando", i); time.sleep(0.05)
    return [Path("a.mp4")]
pr.exportar = exportar_falso
ok(c.post(ruta_proyecto + "/exportar", data={"formato": "youtube"}).status_code == 200, "exportar empieza")
ok(esperar(lambda: (c.get(ruta_proyecto + "/exportar").json().get("progreso") or 0) > 5), "exportar: muestra avance")
ok(c.post(ruta_proyecto + "/exportar", data={"formato": "youtube"}).status_code == 409, "exportar: no se lanza dos veces")
c.post(ruta_proyecto + "/exportar/cancelar")
ok(esperar(lambda: c.get(ruta_proyecto + "/exportar").json().get("cancelado")), "exportar: se cancela")

# --- descarga de modelos no pisa el estado de referencias ---
S._estado_ref(mensaje="REF", progreso=22)
ia.descargar_modelo = lambda m, aviso=None: aviso("Descargando " + m, 50)
c.post("/api/salud/descargar")
esperar(lambda: not S._descarga["hilo"].is_alive())
ok(S._estado_ref().get("mensaje") == "REF", "descarga: no toca el estado de los videos de referencia")
ok(c.get("/api/salud").json()["descarga"].get("mensaje") == "Modelos listos", "descarga: tiene su propio estado")

# --- actualizar con trabajos en marcha: pausa, guarda y al abrir retoma ---
actualizar.buscar = lambda: {"hay": True, "rapida": True, "app_zip": "x", "local": "0", "remota": "1"}
aplicado = []
actualizar.aplicar = lambda url, esperar=False: aplicado.append(url)
def entender_lento():
    while not pr._parar.is_set(): time.sleep(0.1)
    pr.revisar_parada()
pr.entender = entender_lento
pr.guardar_estado(error=None, detenido=False); pr.correr_todo()
time.sleep(0.5)
r = c.post("/api/actualizacion")
ok(r.status_code == 409 and r.json()["detail"] == "ocupado", "actualizar: avisa que hay trabajos")
r = c.post("/api/actualizacion", data={"pausar": "true"})
ok(r.status_code == 200, "actualizar: acepta pausar todo")
ok(esperar(lambda: aplicado), "actualizar: pausa y luego aplica")
ok(S.REANUDAR.exists() and nombre_proyecto in S.REANUDAR.read_text(), "actualizar: anota qué retomar")
retomado = []
pr.correr_todo = lambda: retomado.append(1)
S._reanudar_tras_actualizar()
ok(retomado and not S.REANUDAR.exists(), "al abrir: retoma el proyecto pausado")

# --- cancelar la actualización mientras pausa ---
aplicado.clear()
pr2 = P.Proyecto(pr.dir)
bloqueo = threading.Event()
pr2.entender = lambda: bloqueo.wait(30)  # un paso muy largo que no se deja pausar
S._abiertos[nombre_proyecto] = pr2
pr2.guardar_estado(error=None, detenido=False); pr2.correr_todo()
time.sleep(0.5)
c.post("/api/actualizacion", data={"pausar": "true"}); time.sleep(1.5)
c.post("/api/actualizacion/cancelar")
ok(esperar(lambda: actualizar.estado.get("cancelado")), "actualizar: se puede cancelar mientras espera")
ok(not aplicado and not S.REANUDAR.exists(), "actualizar cancelada: no aplica ni deja pendientes")
bloqueo.set(); esperar(lambda: not pr2.trabajando)

# --- ayuda ---
d = c.get("/api/diagnostico").json()["texto"]
ok("Resumen Editor" in d and "Trabajando" in d, "diagnóstico: arma el informe")
ok(c.post("/api/pausar_todo").status_code == 200, "pausar todo responde")
ok(c.get("/api/salud").json().get("disco_libre_gb") is not None, "salud: espacio en disco")
r = c.get("/")
ok(r.status_code == 200 and "btn-ayuda" in r.text, "ventana: tiene el botón Ayuda")

print(f"== fallos: {len(fallos)}", flush=True)
os._exit(1 if fallos else 0)
