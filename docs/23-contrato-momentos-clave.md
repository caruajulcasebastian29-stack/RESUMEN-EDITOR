# Contrato: momentos clave → montaje

Acuerda cómo pasa Claude (`resumen_editor/cerebro/momentos_clave.py`) sus propuestas de toma al montaje de
Codex. El mapa propone; el montaje aplica lo confirmado y lo muestra en la vista previa.

## Cómo se llama

```python
from resumen_editor.cerebro import momentos_clave
datos = momentos_clave.para_proyecto(proyecto.dir)   # escribe proyecto/momentos_clave.json
```

Usa `guion.json`, la voz de cada frase (`voz/NNN.wav`, solo para saber cuánto dura) y lo que dejó el análisis
en `entender/`: `tomas.json`, `imagen.json`, `mapa.json` y `sonidos.json`. Si existe `origen.mp4`, también
mide dónde se mueve más la imagen dentro de la toma. Todos los tiempos de la película van en **segundos del
video de origen**, los mismos de `fuente`.

## `momentos_clave.json`

```json
{"version": 1,
 "frases": [
  {"id": 12, "tratamiento": "accion", "estado": "por_confirmar", "confianza": "alta",
   "palabra": "abre", "evidencia_insuficiente": false,
   "toma": {"n": 48, "inicio": 112.0, "fin": 114.0, "descripcion": "Una mujer rubia abre una puerta…"},
   "evidencia": {"coincide": ["puert"], "aspecto": ["rubia"], "pistas_imagen": ["puerta"],
                 "sonido": {"tipo": "pasos_puerta", "inicio": 112.8}, "movimiento": null, "voz_estimada": true},
   "ancla": {"inicio": 112.5, "fin": 113.7, "voz": 0.9}, "cabe_en_una_toma": false,
   "aviso": "Con la marca, toda la frase tiene que salir de esta toma y no cabe: …",
   "motivo": "La voz dice «abre» a los 0.9 s y la toma 48 lo muestra (puerta); se oye pasos puerta a los 112.8 s. …"},
  {"id": 13, "tratamiento": "aguantar_reaccion", "toma": {"n": 49, "…": "…"}, "aguantar_s": 2.4,
   "colocar": "al_final_de_la_frase"},
  {"id": 14, "tratamiento": "remate_mapache", "gesto": "remate", "ancla": null}
 ],
 "resumen": {"accion": 4, "aguantar_reaccion": 3, "remate_mapache": 2, "sin_evidencia": 1,
             "anclas": 3, "anclas_que_no_caben": 3}}
```

| Campo | Qué es |
|---|---|
| `tratamiento` | `accion`: la frase dice una acción física y se propone la marca. `aguantar_reaccion`: una cara que reacciona y conviene aguantarla `aguantar_s` al final de la frase. `remate_mapache`: un comentario del narrador; el mapache entra con `[gesto: …]`. Solo aparecen las frases con algo que proponer. |
| `ancla` | El mismo formato de `Frase.ancla` (`inicio`, `fin` en la película; `voz` en la voz de la frase): la acción empieza 0,3 s antes del instante y se ve hasta 0,9 s después. `voz` es donde empieza el verbo en la voz. Solo se propone con una prueba propia de la acción: algo en la imagen que la muestra o el sonido que la acompaña. Si la confianza es baja, `ancla` es `null`. |
| `evidencia` | `coincide`: palabras de la frase que salen en la descripción de la toma. `aspecto`: rasgos del personaje nombrado (de `mapa.json`). `pistas_imagen`: lo que muestra la acción («puerta», «besa»). `sonido`: el sonido de la película que marca el instante. `movimiento`: el segundo donde más cambia la imagen; solo dice **cuándo**, no **qué**, y no cuenta como prueba. `voz_estimada`: el instante del verbo es una estimación por la longitud de las palabras. |
| `confianza` | `alta`: dos pruebas propias, o una y dos palabras que coinciden. `media`: una prueba propia o dos palabras. `baja`: evidencia insuficiente, sin marca. |
| `cabe_en_una_toma` | Si la marca funcionaría con el montaje de hoy (ver abajo). |
| `estado` | Todo va `por_confirmar`. Un remate que se pasaría de 3 apariciones del mapache por minuto va como `omitir`. |
| `descartadas` | Tomas que no se usan en el gancho porque adelantarían una revelación (último cuarto o hecho con importancia 5). |

## Lo que necesita el montaje (Codex)

1. **La marca hoy casi nunca cabe.** `cortes.Elector._elegir_ancla` exige que **toda la frase** salga de la toma
   marcada (`desde = inicio - voz`, `hasta = desde + dur`). Con tomas de 1,5 s y frases de 3 a 6 s, en las cuatro
   referencias probadas no cupo ninguna de las marcas propuestas. Propuesta: con marca, que la toma marcada
   cubra solo `[voz, voz + (fin - inicio)]` y que el resto de la frase se llene con el reparto normal antes y
   después. Otra opción es dividir la frase justo antes del verbo, pero eso cambia la voz.
2. **El instante del verbo es estimado.** Al tener la voz final (Fish Audio, `voz_final.alinear`) o al medirla con
   `tiempos_voz.medir`, se pasa `tiempos` y `voz` sale medido. Si la voz cambia, la marca se recalcula. Una
   marca confirmada sobre otra voz no vale (`ancla_voz`).
3. **El mapache** ya entra con `Frase.gesto`. El remate propuesto se aplica escribiendo `[gesto: remate]` en la
   frase.
4. **Reacción aguantada.** El reparto actual corta cada ~1,5 s. Para aguantar una reacción, la toma propuesta
   debe ocupar los últimos `aguantar_s` de la frase.

## Lo que revisa cada uno

- **Codex** comprueba en la vista previa que la toma muestra lo que dice la narración.
- **Claude** revisa que los cortes no se coman la acción, no adelanten una revelación y no dejen pausas
  incómodas.

## Prueba con las referencias (narración real, ±2 s de margen alrededor de cada frase)

| Video | Frases | Acción | Reacción | Remate | Sin evidencia |
|---|---|---|---|---|---|
| 4.4 (comedia) | 76 | 4 | 3 | 2 | 1 |
| 5.5 (comedia) | 149 | 6 | 4 | 0 | 5 |
| 6.6 (romance) | 151 | 4 | 4 | 4 | 5 |
| 10.10 (comedia) | 277 | 7 | 1 | 0 | 6 |

Revisé a ojo el fotograma de cada propuesta. Los besos y las reacciones de sorpresa salen bien, por ejemplo
la jefa en la puerta en 5.5 o la boca abierta en 4.4. Fallan los verbos que el narrador usa de paso, aunque a
veces la toma elegida es correcta igual. Por eso todo va por confirmar.

## Límites que conviene saber

- La descripción de cada toma sale de **un solo fotograma**. Una acción («abre la puerta») muchas veces no se ve
  en él. El sonido y el movimiento ayudan a ubicar el instante, pero no sustituyen ver la toma.
- Las narraciones largas tienen pocas acciones físicas y muchos verbos usados de paso («agarró confianza»).
  Los usos figurados más comunes se descartan, pero no todos.
- No se probó todavía con un proyecto real de la app (guion + voz del mapache). En la PC no hay proyectos.
