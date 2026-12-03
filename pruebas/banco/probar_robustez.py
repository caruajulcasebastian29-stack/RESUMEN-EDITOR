"""Prueba de que un error del modelo ya no tumba el estudio (con Ollama falso)."""
import json, os, sys, time, threading, faulthandler
faulthandler.dump_traceback_later(240, exit=True)
from pathlib import Path
raiz = Path(sys.argv[1]); sys.path.insert(0, str(raiz))
os.environ["RESUMEN_EDITOR_DATOS"] = sys.argv[2]
from resumen_editor.cerebro import ia, imagen
import resumen_editor.servidor as S
import resumen_editor.proyecto as P

fallos = []
def ok(c, m):
    print(("ok   " if c else "FALLA ") + m, flush=True)
    if not c: fallos.append(m)

ia.ESPERA_REINTENTO_S = 0
ia.nombre = lambda papel: "falso"
toma_buena = {"tipo": "pelicula", "descripcion": "un hombre corre", "personajes": [], "emocion": "tensión",
              "texto": "", "superpuesto": []}

def ollama_falso(respuestas):
    cola = list(respuestas); pedidos = []
    def _post(ruta, datos, espera=1800):
        pedidos.append(datos)
        r = cola.pop(0) if cola else {"response": ""}
        if isinstance(r, Exception): raise r
        return r
    ia._post = _post
    return pedidos

# 1. respuesta vacía y luego buena: reintenta con más contexto y menos imágenes
pedidos = ollama_falso([{"response": ""}, {"response": json.dumps(toma_buena)}])
img = Path(sys.argv[2]) / "f.jpg"; img.write_bytes(b"x")
r = ia.estructurado("p", imagen.Toma, papel="vision", imagenes=[img, img], contexto=4096)
ok(r.descripcion == "un hombre corre", "vacía y luego buena: se recupera")
ok(pedidos[1]["options"]["num_ctx"] == 8192 and len(pedidos[1]["images"]) == 1, "al reintentar sube el contexto y deja una imagen")

# 2. texto alrededor del JSON
ollama_falso([{"response": "Claro:\n```json\n" + json.dumps(toma_buena) + "\n```"}])
ok(ia.estructurado("p", imagen.Toma).tipo.value == "pelicula", "JSON rodeado de texto: lo encuentra")

# 3. solo escribió en «thinking»
ollama_falso([{"response": "", "thinking": json.dumps(toma_buena)}])
ok(ia.estructurado("p", imagen.Toma).emocion == "tensión", "respuesta en el razonamiento: la usa")

# 4. Ollama se cae (500) y luego responde
ollama_falso([ia.ErrorIA("Ollama respondió 500: model runner has unexpectedly stopped"), {"response": json.dumps(toma_buena)}])
ok(ia.estructurado("p", imagen.Toma).tipo.value == "pelicula", "Ollama se cae una vez: espera y sigue")

# 5. un error que no es pasajero no se reintenta
ollama_falso([ia.ErrorIA("Ollama respondió 404: model not found")])
try:
    ia.estructurado("p", imagen.Toma); ok(False, "404 debía avisar")
except ia.ErrorIA as e:
    ok("404" in str(e), "modelo que no existe: avisa al toque sin reintentar")

# 6. siempre vacía: error claro
ollama_falso([])
try:
    ia.estructurado("p", imagen.Toma); ok(False, "siempre vacía debía fallar")
except ia.ErrorIA as e:
    ok("intentos" in str(e), "siempre vacía: error claro tras los intentos")

# 7. en blanco con la forma del esquema
v = ia.vacio(imagen.Toma)
ok(v["tipo"] == "otro" and v["personajes"] == [] and imagen.Toma.model_validate(v), "vacio(): respuesta en blanco válida")

# 7b. un modelo que se queda pensando hasta el límite: se cambia solo a otro de visión instalado
import importlib
nombre_real = importlib.reload(importlib.import_module("resumen_editor.cerebro.ia")).nombre
from resumen_editor.cerebro import ia as ia2
ia2.ESPERA_REINTENTO_S = 0
ia2.instalados = lambda: ["qwen3-vl:4b", "qwen2.5vl:3b"]
ia2.MODELOS["vision"] = "qwen3-vl:4b"
modelos_usados = []
def _post2(ruta, datos, espera=1800):
    modelos_usados.append(datos["model"])
    if datos["model"] == "qwen3-vl:4b":
        return {"response": "", "thinking": "<think>Okay, let's see...", "done_reason": "length"}
    return {"response": json.dumps(toma_buena), "done_reason": "stop"}
ia2._post = _post2
r = ia2.estructurado("p", imagen.Toma, papel="vision", imagenes=[img])
ok(r.descripcion == "un hombre corre" and modelos_usados == ["qwen3-vl:4b", "qwen2.5vl:3b"],
   f"modelo que piensa sin responder: cambia solo a otro ({modelos_usados})")
ok(ia2.nombre("vision") == "qwen2.5vl:3b", "y sigue usando el que sí responde")
importlib.reload(ia2); ia = ia2
ia.ESPERA_REINTENTO_S = 0
ok(ia.MODELOS["vision"] == "qwen2.5vl:3b", "el modelo de visión por defecto ya no es uno que piensa")
imagen.ia = ia

# 8. mirar cada toma: una toma que falla no tumba el estudio, y se revisa la pausa en cada toma
car = Path(sys.argv[2]) / "ref"; car.mkdir()
imagen._fotograma = lambda video, t, destino: img
imagen._huella = lambda ruta: __import__("numpy").random.randint(0, 2, 64).astype(bool)
llamadas = {"n": 0}
def estructurado_falso(*a, **k):
    llamadas["n"] += 1
    if llamadas["n"] == 3: raise ia.ErrorIA("El modelo no devolvió un JSON válido")
    return imagen.Toma.model_validate(toma_buena)
ia.estructurado = estructurado_falso
ia.liberar = lambda papel: None
tomas = [{"n": i, "inicio": i, "fin": i + 1} for i in range(12)]
avisos = []
hechas = imagen.analizar(Path("v.mp4"), car, tomas, aviso=lambda m, p: avisos.append(p))
ok(len(hechas) == 12 and hechas[2].get("sin_describir") and hechas[3]["descripcion"], "una toma fallida se salta y sigue")
ok(len(avisos) == 12, f"revisa la pausa en cada toma ({len(avisos)} de 12)")
class Pausa(Exception): pass
car2 = Path(sys.argv[2]) / "ref2"; car2.mkdir()
def aviso_pausa(m, p):
    if p > 40: raise Pausa()
try:
    imagen.analizar(Path("v.mp4"), car2, tomas, aviso=aviso_pausa)
except Pausa:
    pass
ok(len(json.loads((car2 / "imagen.json").read_text())) == 5, "al pausar, lo mirado queda guardado")

# 8b. al reanudar, las tomas que quedaron en blanco se vuelven a mirar
llamadas["n"] = 100  # ya no falla
hechas2 = imagen.analizar(Path("v.mp4"), car, tomas, aviso=lambda m, p: None)
ok(not any(h.get("sin_describir") for h in hechas2) and len(hechas2) == 12, "al reanudar, rehace las tomas en blanco")

# 9. el estudio de un video se reintenta solo si algo falla
S.ESPERA_REINTENTO_S = 1
from resumen_editor.cerebro import aprender
veces = {"n": 0}
def aprender_falso(destino, aviso=None):
    veces["n"] += 1
    aviso("Mirando cada toma", 55.5)
    if veces["n"] < 3: raise ia.ErrorIA("se cayó Ollama")
aprender.aprender = aprender_falso
S._repasar = lambda forzar=False: None
v = Path(sys.argv[2]) / "referencias_videos" / "peli.mp4"; v.parent.mkdir(parents=True, exist_ok=True); v.write_bytes(b"x")
S._empezar_estudio(v); S._ref["hilo"].join(30)
e = S._estado_ref()
ok(veces["n"] == 3 and e.get("progreso") == 100 and not e.get("error"), f"referencia: se reintenta sola y termina ({veces['n']} intentos)")
veces["n"] = -10
S._empezar_estudio(v); time.sleep(0.5); S._ref["parar"].set(); S._ref["hilo"].join(30)
ok(S._estado_ref().get("pausado"), "referencia: se puede pausar mientras espera el reintento")
veces["n"] = -10
S.REINTENTOS = 2
S._empezar_estudio(v); S._ref["hilo"].join(30)
ok(bool(S._estado_ref().get("error")), "referencia: tras los reintentos sí muestra el error")
ok(S._estado_ref().get("progreso") == 55.5, "progreso con decimales")

# 10. proyecto: se reintenta solo
P.ESPERA_REINTENTO_S = 1
pr = P.Proyecto.crear(Path(sys.argv[3]), "proy")
cuenta = {"n": 0}
def entender_falso():
    cuenta["n"] += 1
    if cuenta["n"] < 2: raise RuntimeError("se cayó Ollama")
    (pr.analisis).mkdir(exist_ok=True); (pr.analisis / "diagnostico.json").write_text("{}")
pr.entender = entender_falso
pr.limpiar = lambda: (pr.dir / "limpieza.json").write_text("{}")
pr.escribir_guion = lambda: (pr.dir / "guion.json").write_text("{}")
pr.generar_voz = lambda: None; pr.montar = lambda: None
pr.correr_todo(); pr._hilo.join(30)
ok(cuenta["n"] == 2 and not pr.estado().get("error"), "proyecto: se reintenta solo y sigue")

# 11. la ventana tiene los porcentajes
html = (raiz / "interfaz" / "index.html").read_text(encoding="utf-8")
ok("toFixed(2)" in html and "fila-barra" in html, "ventana: porcentaje con dos decimales al final de cada barra")

print(f"== fallos: {len(fallos)}", flush=True)
os._exit(1 if fallos else 0)
