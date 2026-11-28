#!/usr/bin/env bash
# Tarea del banco: que un error del modelo no tumbe el estudio (reintentos inteligentes, trozos que fallan se
# saltan, trabajos que se reintentan solos), pausa en cada toma y porcentaje con dos decimales en las barras.
# 1. Aplica pruebas/parches/arreglos4.patch.
# 2. Prueba con un Ollama falso (probar_robustez.py), repite la prueba de controles y una exportación real.
# 3. Si todo pasa, guarda en main.
set -u
mkdir -p salida
git apply --recount --whitespace=nowarn pruebas/parches/arreglos4.patch && echo "parche aplicado" || { echo "EL PARCHE NO APLICA"; exit 1; }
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

echo "== fallos: $fallos"
if [ "$fallos" = 0 ]; then
  git config user.name "caruajulcasebastian29-stack"
  git config user.email "caruajulcasebastian29@gmail.com"
  git add resumen_editor interfaz
  git commit -q -m "Un error del modelo ya no tumba el estudio; pausa en cada toma; porcentaje con dos decimales

- Ollama: si responde vacío, con texto de más, se cae o se queda sin memoria, se reintenta cambiando algo
  (más contexto, una sola imagen, otra temperatura) y esperando un poco.
- Una toma, tramo o grupo de frases que el modelo no pudo leer se deja en blanco y el estudio sigue.
- Videos de referencia, personaje, estudio y proyectos se reintentan solos (3 veces, desde donde quedaron)
  antes de mostrar un error; se pueden pausar mientras esperan.
- «Mirando cada toma» guarda y revisa la pausa en cada toma (antes cada 10).
- Cada barra amarilla muestra su porcentaje con dos decimales.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_013161zHSZBE4nQwTJKom1uG" && git push -q origin HEAD:main && echo "arreglos guardados en main"
fi
