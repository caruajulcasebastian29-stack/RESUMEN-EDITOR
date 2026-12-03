#!/usr/bin/env bash
# Tarea del banco: modelo de visión que sí responde (qwen2.5vl:3b; el qwen3-vl:4b «pensante» devolvía vacío),
# cambio automático si un modelo se queda pensando, tomas en blanco que se vuelven a mirar, porcentaje al final
# de cada barra.
# 1. Aplica pruebas/parches/arreglos5.patch.
# 2. Prueba con un Ollama falso (probar_robustez.py), repite la prueba de controles y una exportación real.
# 3. Si todo pasa, guarda en main.
set -u
mkdir -p salida
git apply --recount --whitespace=nowarn pruebas/parches/arreglos5.patch && echo "parche aplicado" || { echo "EL PARCHE NO APLICA"; exit 1; }
fallos=0
python -m pip install -q torch --index-url https://download.pytorch.org/whl/cpu && python -m pip install -q -r instalador/requirements-windows.txt 2>&1 | tail -2

# todos los módulos de la app se pueden importar
python - <<'PY' || fallos=$((fallos+1))
import importlib, pkgutil, sys
sys.path.insert(0, ".")
import resumen_editor
malos = []
for m in pkgutil.walk_packages(resumen_editor.__path__, "resumen_editor."):
    if m.name.endswith("lanzador"):
        continue
    try:
        importlib.import_module(m.name)
    except Exception as e:
        malos.append(f"{m.name}: {e}")
print("módulos con error:", malos or "ninguno")
assert not malos
PY

# los controles
D=$(mktemp -d); head -c 1000 /dev/urandom > $D.mp4
timeout 600 python -u pruebas/banco/probar_controles.py "$PWD" "$D" "$D.mp4" 2>&1 | tee salida/controles.txt
grep -q "== fallos: 0" salida/controles.txt || fallos=$((fallos+1))
R=$(mktemp -d); head -c 1000 /dev/urandom > $R.mp4
timeout 600 python -u pruebas/banco/probar_robustez.py "$PWD" "$R" "$R.mp4" 2>&1 | tee salida/robustez.txt
grep -q "== fallos: 0" salida/robustez.txt || fallos=$((fallos+1))

# exportación real: con avance, en partes, y se puede cancelar sin dejar archivos a medias
E=$(mktemp -d)
ffmpeg -loglevel error -f lavfi -i testsrc=size=640x360:rate=30 -f lavfi -i sine -t 20 -shortest -c:v libx264 -c:a aac $E/v.mp4
RESUMEN_EDITOR_DATOS=$E/datos python - <<PY || fallos=$((fallos+1))
import sys, shutil, threading
sys.path.insert(0, ".")
from pathlib import Path
import resumen_editor.proyecto as P
p = P.Proyecto.crear(Path("$E/v.mp4"), "x"); shutil.copy("$E/v.mp4", p.dir / "resumen.mp4")
av = []
s = p.exportar("tiktok", 2, aviso=lambda m, pr: av.append(pr))
assert len(s) == 2 and all(x.stat().st_size > 10000 for x in s) and av and av[-1] > 90, (s, av[-3:])
ev = threading.Event(); threading.Timer(1.0, ev.set).start()
try:
    p.exportar("youtube", 1, aviso=lambda m, pr: None, parar=ev); raise SystemExit("no se canceló")
except P.Cancelado:
    pass
assert not list(p.dir.glob("*parcial*"))
print("exportar real: ok")
PY

# visión real con Ollama: dos tomas de un video de prueba deben salir descritas (no en blanco)
V=$(mktemp -d)
ffmpeg -loglevel error -f lavfi -i testsrc=size=640x360:rate=30 -t 6 -c:v libx264 $V/v.mp4
RESUMEN_EDITOR_DATOS=$V/datos timeout 900 python - <<PY 2>&1 | tee salida/vision.txt || fallos=$((fallos+1))
import sys, time, json
sys.path.insert(0, ".")
from pathlib import Path
from resumen_editor.cerebro import imagen, ia
print("modelo de visión:", ia.nombre("vision"))
car = Path("$V/c"); car.mkdir()
t0 = time.time()
h = imagen.analizar(Path("$V/v.mp4"), car, [{"n": 0, "inicio": 0, "fin": 2}, {"n": 1, "inicio": 3, "fin": 5}])
print(f"{time.time() - t0:.1f} s (CPU del banco, sin tarjeta)")
print(json.dumps(h, ensure_ascii=False)[:600])
assert not any(x.get("sin_describir") for x in h), "quedaron tomas en blanco"
print("visión real: ok")
PY
grep -q "visión real: ok" salida/vision.txt || fallos=$((fallos+1))

echo "== fallos: $fallos"
if [ "$fallos" = 0 ]; then
  git config user.name "caruajulcasebastian29-stack"
  git config user.email "caruajulcasebastian29@gmail.com"
  git add resumen_editor interfaz
  git commit -q -m "Visión con qwen2.5vl:3b (el qwen3-vl:4b pensante devolvía vacío); porcentaje al final de cada barra

- El modelo de visión anterior es la versión que «piensa»: gastaba todo el límite razonando y no respondía.
  qwen2.5vl:3b responde directo en unos 3-4 s por toma.
- Si un modelo se queda pensando sin responder, la app cambia sola a otro instalado.
- Las tomas que quedaron en blanco se vuelven a mirar al reanudar.
- El porcentaje con dos decimales va en la misma línea, al final de cada barra amarilla.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_013161zHSZBE4nQwTJKom1uG" && git push -q origin HEAD:main && echo "arreglos guardados en main"
fi
