#!/usr/bin/env bash
# Tarea del banco: controles de Pausar / Reanudar / Reintentar / Cancelar en todo, turno de la tarjeta compartido,
# actualizar pausando lo que trabaja, exportar con avance y botón Ayuda (informe de fallas).
# 1. Aplica pruebas/parches/arreglos3.patch.
# 2. Prueba cada control con funciones falsas (pruebas/banco/probar_controles.py) y una exportación real con FFmpeg.
# 3. Si todo pasa, guarda en main (y saca del repositorio los __pycache__ que se habían colado).
set -u
mkdir -p salida
git apply --recount --whitespace=nowarn pruebas/parches/arreglos3.patch && echo "parche aplicado" || { echo "EL PARCHE NO APLICA"; exit 1; }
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
timeout 600 python pruebas/banco/probar_controles.py "$PWD" "$D" "$D.mp4" 2>&1 | grep -v Warning | tee salida/controles.txt
grep -q "== fallos: 0" salida/controles.txt || fallos=$((fallos+1))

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
  printf '__pycache__/\n*.pyc\n' > .gitignore
  git ls-files | grep __pycache__ | xargs -r git rm -q --cached
  git add .gitignore resumen_editor interfaz
  git commit -q -m "Pausar, reanudar, reintentar y cancelar en cada trabajo; actualizar pausando lo que trabaja; botón Ayuda

- Personaje: Pausar y Reanudar/Reintentar (también tras cerrar la app); quitar un clip ya no congela la ventana.
- Proyectos esperan su turno de la tarjeta (no chocan con el estudio) y se pueden pausar mientras esperan;
  si la app se cerró a la mitad aparece «Reanudar».
- Exportar en segundo plano con barra de avance y Cancelar.
- Actualizar: si hay trabajos, los pausa, actualiza y al abrir los retoma; se puede cancelar o reintentar.
- Descarga de modelos con su propio avance y Reintentar.
- Subidas con barra y Cancelar; los errores se ven con su detalle; aviso de poco espacio en disco.
- Ayuda: Pausar todo, Copiar informe de fallas, Abrir la carpeta de la app.
- Fuera los __pycache__ del repositorio.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_013161zHSZBE4nQwTJKom1uG" && git push -q origin HEAD:main && echo "arreglos guardados en main"
fi
