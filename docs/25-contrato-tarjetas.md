# Contrato: tarjetas → vista previa y exportación

Acuerda cómo pasa Claude (`resumen_editor/cerebro/tarjetas.py`) el título, los rótulos de personajes y las
tarjetas de lugar y de salto de tiempo a la vista previa de Codex, donde se mueven, corrigen o quitan antes de
exportar.

## Cómo se llama

```python
from resumen_editor.cerebro import tarjetas
datos = tarjetas.para_proyecto(proyecto.dir)   # escribe proyecto/tarjetas.json
```

Usa `guion.json`, la duración de cada voz (`voz/NNN.wav`), `entender/mapa.json` (personajes con nombre,
aspecto y papel; hechos con importancia; título probable), `entender/tomas.json` e `imagen.json`, y
`momentos_clave.json` si existe (las acciones protegidas).

## `tarjetas.json`

```json
{"version": 1,
 "tarjetas": [
  {"id": "titulo-4", "tipo": "titulo", "texto": "SEX ED", "frase_id": 4, "entra_s": 0.0, "dura_s": 2.5,
   "posicion": "centro", "confianza": "alta", "estado": "por_confirmar",
   "motivo": "Abre la historia apenas termina el gancho, para que se sepa qué película es."},
  {"id": "rotulo-7", "tipo": "rotulo", "texto": "Ed", "marca": "[rotulo: Ed]", "frase_id": 7,
   "entra_s": 1.3, "dura_s": 2.0, "posicion": "abajo_izquierda", "confianza": "alta",
   "evidencia": {"nombre_en_la_voz": "Ed", "tomas_con_su_aspecto": [31]},
   "motivo": "Primera vez que la narración nombra a Ed: el rótulo ayuda a ubicarlo. Solo el nombre, sin su papel…"},
  {"id": "tarjeta_tiempo-212", "tipo": "tarjeta_tiempo", "texto": "UN AÑO DESPUÉS",
   "marca": "[tarjeta: UN AÑO DESPUÉS]", "frase_id": 212, "entra_s": 1.6, "dura_s": 1.6, "posicion": "centro",
   "aviso": "Se corrió para no tapar la acción protegida.", "estado": "por_confirmar"}
 ],
 "descartes": [{"tipo": "rotulo", "texto": "Rex", "frase_id": 230,
                "motivo": "Aparece recién en un momento clave del final: presentarlo adelantaría la revelación."}],
 "resumen": {"titulo": 1, "rotulo": 4, "tarjeta_lugar": 0, "tarjeta_tiempo": 2, "para_revisar": 0}}
```

| Campo | Qué es |
|---|---|
| `tipo` | `titulo` · `rotulo` (nombre de un personaje, abajo a la izquierda) · `tarjeta_tiempo` («UN AÑO DESPUÉS», «AL DÍA SIGUIENTE») · `tarjeta_lugar` («NUEVA YORK»). Las duraciones siguen `estilo/montaje.json`: 2,5 s el título, 2 s el rótulo y el lugar, 1,6 s el tiempo. |
| `entra_s`, `dura_s` | Segundo de la voz de la frase en que entra y cuánto dura. El rótulo entra cuando la voz dice el nombre; el tiempo y el lugar, cuando la voz los dice. Es una estimación por la longitud de las palabras, salvo que se pasen tiempos medidos. |
| `marca` | La marca del guion que produce esa tarjeta. El título no tiene marca: es nuevo. |
| `estado` | `por_confirmar`, o `revisar` si tapa una acción protegida o el plano del mapache y no hay otro hueco en la frase. |
| `aviso` | Si se corrió para no tapar algo, o qué tapa. |
| `descartes` | Lo que se pensó y no se propone, y por qué: un personaje que aparece recién en el giro final, uno nombrado una sola vez, un salto corto muy seguido de otro, o algo que quedaría pegado a la tarjeta anterior. |

## Reglas que aplica

- **Nada en el gancho.** El título entra en la primera frase después del gancho.
- **Rótulo:** la primera vez que se nombra a un personaje que sale al menos dos veces. Solo el nombre, nunca el
  papel. Si aparece recién en un hecho clave del último cuarto, no se presenta. Si no hay hueco, espera a la
  próxima vez que se le nombre. Confianza alta si alguna toma de la evidencia muestra a alguien con su aspecto.
- **Tiempo:** saltos claros («un año después», «meses después», «al día siguiente», «esa noche», «mientras
  tanto»). Los saltos cortos llevan tarjeta como mucho cada 2 minutos. «Luego» o «después» sueltos no cuentan.
- **Lugar:** cuando la narración dice que alguien llega, viaja, se muda, regresa o huye a un lugar con nombre
  propio (confianza alta) o a un lugar común como «la universidad» o «el hospital» (media).
- **Entre dos tarjetas, al menos 4 s.**
- **No tapar:** ni la acción protegida (`ancla` de `momentos_clave.json`) ni el plano del mapache al final de una
  frase con `[gesto]`. Primero se corre después; si no cabe, antes; si tampoco, queda `revisar`.

## Lo que necesita el montaje (Codex)

1. **Entrar en su segundo.** Hoy `montaje.montar_frase` pone tarjetas y rótulos desde el segundo 0 de la frase
   (`poner(ruta, 0, cfg[tipo]["duracion_s"], True)`). Hace falta respetar `entra_s` y `dura_s`; si no, el rótulo
   sale antes de que la voz diga el nombre y la tarjeta puede caer encima de la acción.
2. **El título** no tiene marca en el guion. Se dibuja con el mismo estilo que `tarjeta_tiempo`, o con uno propio.
3. **Subtítulos y rótulos.** El rótulo va abajo a la izquierda (al 80 % del alto). Si los subtítulos van abajo al
   centro, un nombre largo puede chocar: conviene comprobarlo en la vista previa.

## Prueba con las referencias

Usé la narración real de dos videos de referencia (cada frase con su tiempo) y los personajes que nombra. Luego
comparé con lo que el canal puso en pantalla (`texto.json`):

| Video | Tarjeta | Propuesta | El canal |
|---|---|---|---|
| 4.4 | rótulo Mark | 24,6 s | 23,6 s |
| 4.4 | rótulo Amy | 57,2 s | 57,1 s |
| 4.4 | rótulo Lynn | 69,4 s | 68,2 s |
| 4.4 | rótulo Russell | 94,0 s | 95,1 s |
| 4.4 | rótulo Scott | 116,6 s | 116,0 s |
| 10.10 | UN AÑO DESPUÉS | 843,1 s | «ONE YEAR LATER», 843,2 s |

En 10.10 el canal no puso rótulos de personajes. La propuesta trae cuatro, y además tres «AL DÍA SIGUIENTE» que
el canal no usó. Son decisiones de estilo que Jhon puede quitar desde la vista previa.

## Límites

- Los nombres y los papeles salen de `mapa.json`. Si el análisis confunde a dos personajes, el rótulo hereda el
  error.
- El lugar solo se detecta con verbos de movimiento. Una escena que empieza «En la mansión…» sin un verbo así
  no lleva tarjeta.
- Todavía no se probó con un proyecto real de la app: en la PC no hay proyectos.
