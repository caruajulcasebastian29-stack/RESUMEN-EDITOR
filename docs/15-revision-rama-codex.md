# 15 · Revisión de la rama `codex/resumen-editor-verificacion` (29d415f) — por Claude

Fecha: 05-12-2026. Revisé el código contra `main` (c1ff459) y corrí las pruebas en Linux.

## Resultado de las pruebas

| Prueba | `main` | Rama de Codex |
|---|---|---|
| `python -m unittest pruebas.test_flujo_editor` (nueva) | — | 15 pruebas, OK (2 omitidas) |
| `pruebas/banco/probar_robustez.py` | 21 ok, 0 fallos | 21 ok, 0 fallos |
| `pruebas/banco/probar_controles.py` | 28 ok, 0 fallos | **se detiene en la prueba 9** (`KeyError: 'estado'`) |

## Lo que está bien

- `cerebro/cortes.py`: ya no rellena con tomas de otro momento ni estira una toma fuera de su tramo; si
  falta imagen dentro de la evidencia, lo dice. Acepta tiempos de palabra medidos. Corrige dos de las
  fallas que la propia revisión de Codex encontró en `main`.
- Carpetas de proyecto con identificador único: dos resúmenes con el mismo nombre ya no se pisan.
- Prueba nueva con archivos reales generados por FFmpeg (importación, límites, exclusiones, voz dañada,
  render previo conservado, exportación editable).
- La exportación OTIO comprime los medios con la línea de tiempo.

## Lo que hay que corregir antes de unir a `main`

1. **El banco de pruebas existente se rompe.** `probar_controles.py` crea un proyecto con
   `Proyecto.crear(video, "proy1")` y lo busca por la carpeta `proy1`. Con el cambio a carpetas con
   identificador único, esa carpeta ya no existe y la ruta `/api/proyectos/proy1` responde 404. El cambio de
   diseño es bueno; hay que actualizar la prueba (usar `pr.dir.name`) y correr el banco completo.
2. **Se modificó `instalador/requirements-windows.txt`** (`piper-tts==1.8.0`). Va contra la regla del
   proyecto: cambia la huella de requisitos y la actualización deja de ser «rápida»; Jhon tendría que bajar el
   instalador completo (~860 MiB). Piper debe entrar por `resumen_editor/complementos.txt`, y el código debe
   avisar con claridad si todavía no está instalado.
3. **`instalador/version.txt` sube a 0.4.0 dentro de la rama.** Con el flujo actual, al unir a `main` se
   publica una versión automáticamente. Dejar la versión en 0.3.6 en la rama y subirla solo cuando Jhon apruebe.

## Para revisar después (no bloquea)

- Si falta imagen en una frase, el proceso se detiene y pide acortar la frase. En una película de 25–30 min
  puede pasar varias veces: mejor juntar **todas** las frases con imagen insuficiente en una sola lista,
  seguir con el resto y mostrar esa lista al final (o dejar que el guionista las reescriba solo).
- Las otras dos fallas de `main` señaladas por Codex (bajada fija de la música y censura por la cola del WAV)
  pasan al encargo de montaje y mezcla de Codex (`docs/14`, reparto).
- La guía `docs/12-flujo-local-verificado.md` menciona Blender como herramienta; según el acuerdo queda para
  más adelante.

Cuando estén resueltos los puntos 1 a 3, la rama se puede unir a `main` con la aprobación de Jhon.
