# 16 · Revisión cruzada — Claude revisa a Codex y se revisa a sí mismo

Fecha: 05-12-2026. Pruebas corridas en Linux contra el commit exacto de cada rama.

## A. Rama de Codex `codex/montaje-exportacion-revision` (5b272d0)

| Prueba | Resultado |
|---|---|
| `python -m unittest pruebas.test_flujo_editor` | 16 OK (2 omitidas) |
| `pruebas/banco/probar_robustez.py` | 21 ok, 0 fallos |
| `pruebas/banco/probar_controles.py` | **se detiene en la prueba 9** (`KeyError: 'estado'`) — igual que en la rama anterior |

### Lo que sigue sin corregir de la revisión anterior (`docs/15`)

1. **El banco existente se rompe** (`probar_controles.py`, carpetas con identificador único). Bloquea la unión.
2. **`instalador/requirements-windows.txt` sigue con `piper-tts==1.8.0`.** Bloquea la unión: obliga a bajar el instalador completo. Debe ir por `resumen_editor/complementos.txt`.
3. **`instalador/version.txt` sigue en 0.4.0.** Bloquea la unión: al unir a `main` se publica sola una versión.

### Fallas nuevas

4. **El reparto no coincide con el acuerdo.** `docs/14-revision-cruzada-montaje.md` (de esta rama) asigna «mezcla y censura» a Claude; el acuerdo vigente en `main`
   (`docs/14-acuerdo-y-reparto.md`) se las asigna a Codex. Además, los dos documentos usan el número 14. Propuesta: Codex se queda con
   montaje **y mezcla** (cuatro pistas, bajada de música según la voz, censura en la palabra marcada), como dice el acuerdo; renombrar su
   documento a `docs/17-revision-cruzada-montaje.md`. Que lo decida Jhon si hay desacuerdo.
5. **La marca de momento imprescindible obliga a usar una sola toma para toda la frase** (`cerebro/cortes.py`, `_elegir_ancla`): exige
   que una toma cubra desde `inicio - voz` hasta el final de la voz. En una frase de 5–6 s eso deja un plano largo, justo lo que el
   acuerdo quiere evitar (cortes cada 1,5–2 s), o falla si las tomas son cortas. Propuesta: anclar solo la toma que contiene la acción
   (que la acción caiga en su palabra) y repartir el resto de la frase con el `Elector` normal, antes y después de esa toma.
6. **Si cambia la voz, el montaje se detiene** (`proyecto.py`: «La voz de la frase cambió. Vuelve a confirmar…»). Cuando se genere la
   voz final, todas las frases con marca pararán el proceso. Propuesta: recalcular el instante con los tiempos por palabra de la voz nueva
   (la palabra marcada sigue siendo la misma), seguir, y dejar la frase en la lista de revisión.
7. **La marca se escribe a mano en segundos.** Jhon no debería teclear tiempos. La app debe proponer la marca (buscador de tomas del
   paso 2, de Claude) y Jhon solo confirma con ✓; el ingreso manual queda como opción avanzada.
8. La rama no incluye los últimos cambios de `main` (`docs/14-acuerdo-y-reparto.md`, `docs/15`, `AGENTS.md`). Conviene integrarlos.

## B. Autorrevisión de la rama de Claude `claude/fase2-aprender` (PR #3)

Fallas o límites que encontré en mi propio trabajo:

1. **`comparar._hechos` siempre devuelve una lista vacía.** Busca una ficha «en tiempo de película», pero la ficha se construye en el tiempo del
   resumen de la App 1. Falta convertir la ficha al tiempo de la película usando `alinear` (o el `sourceStart` del plan de Labs). Se corrige en
   la siguiente entrega.
2. **`alinear` solo está probado con videos sintéticos.** Con escenas oscuras o planos muy parecidos, una huella de 64 bits puede confundir
   momentos. Falta probarlo con una película real y su resumen de canal; si falla, se refuerza con SigLIP 2 (que también es mío).
3. **El umbral de «escena clave» (8 s de pantalla en el resumen del canal) es una suposición.** Debe calibrarse con las primeras películas.
4. **Las reglas se guardan en un archivo JSON con un cerrojo de un solo proceso.** Basta para la app (un solo proceso), pero si algún día corren
   dos procesos a la vez, habría que bloquear el archivo.
5. **La lista de frases de salto de tiempo es fija** (`ficha.SALTOS`). Se le escapará alguna forma de decirlo; el modelo de texto debería
   completarla en el paso de entender.

Ninguna de estas rompe lo que ya existe (banco 28/0 y 21/0, 10 pruebas nuevas OK), pero la 1 y la 2 deben resolverse antes de marcar el PR como listo.

## C. Interfaz

Claude rehizo la presentación de la interfaz en la rama `claude/interfaz-profesional` (sobre la rama de Codex): barra lateral, barra
superior con el estado del equipo, pasos del proyecto como línea de tiempo, paneles, botones, campos y ventanas con un estilo único. **No cambia la
lógica**: todos los identificadores y funciones siguen iguales (16 pruebas OK). Se une después de la rama de Codex.
