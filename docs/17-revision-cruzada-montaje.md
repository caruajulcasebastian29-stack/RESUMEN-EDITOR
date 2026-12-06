# Revisión cruzada de Resumen Editor

Esta rama continúa el piloto del PR #1. El montaje y la exportación se revisan como cambios propios antes de integrar la app. La edición usa las mismas reglas para todas las películas.

## Reparto acordado

| Quién | Entrega | Momento de la revisión cruzada |
|---|---|---|
| Codex | Montaje de prueba, anclas de imagen y voz, mezcla, censura, exportación portátil y sus comprobaciones. | Claude revisa el resultado, busca errores y señala lo que falta para cruzar el límite de entrega. |
| Claude | Revisión del piloto anterior, entrenamiento del paso 2, autocorrección de memoria, buscador visual y audición de voz. | Codex revisa su rama, comprueba la interfaz del montaje y repite las pruebas con material distinto. |
| Jhon | Decide qué voz convence, aprueba o rechaza lotes y aprueba la integración. | Juzga el resultado mirando y escuchando ejemplos. |

Cada revisión debe indicar archivo y línea, qué falla, cómo se comprobó y qué se propone. Las pruebas de una rama se revisan contra su commit exacto. El caso del piano sirve para detectar regresiones. La versión de producto tiene que generar resúmenes de géneros distintos.

## Entrega de esta rama para revisión

- En **Guion del mapache**, abrir **Marcar momento imprescindible**. Indicar inicio y fin en el reloj del video importado, y el instante relativo al comienzo de la voz de esa frase. El editor desplaza la toma para hacer coincidir ambos momentos. Si la voz y la acción no caben juntas dentro de una toma válida, el montaje señala el problema y conserva el MP4 que ya estaba listo. Por ahora la marca cubre una acción dentro de una toma continua. Se puede dividir una frase que necesita planos separados.
- La exportación editable entrega también **subtitulos.srt**, por separado y en el ZIP, con tiempos de la narración y sin extender el texto durante las pausas añadidas. El proyecto editable conserva los tramos de imagen y la marca de acción en sus metadatos. Combina el video ya compuesto y un WAV de narración. La separación de ambiente, música y audio original queda para la entrega de mezcla de Codex.
- La prueba reproducible crea una acción visual sintética, guarda la marca usando la API, renderiza con FFmpeg y comprueba los píxeles antes, durante y después del momento. También comprueba los subtítulos de dos frases y la conservación de la versión exportada si se introduce una marca que no cabe.

## Datos que comparte el paso 2 con el montaje

| Dato | Significado |
|---|---|
| Identificador de frase y tramo de origen | Permiten mantener enlazadas la prueba, el texto y el corte. |
| Marca opcional `ancla` con `inicio`, `fin` y `voz` | Los dos primeros tiempos son segundos del MP4 que usa el editor. `voz` es el inicio de la acción medido desde el comienzo del WAV de esa frase. La memoria y el análisis pueden proponer la marca. El montaje usa una marca ya confirmada. |
| Cambio de guion | Si se modifica el texto, la marca anterior se vuelve a comprobar. Guardar la frase sin una nueva marca retira la antigua para evitar que una nueva locución herede un tiempo viejo. |

## Banco de evaluación acordado

1. **Comedia o drama de conversación.** Quién habla, quién reacciona y qué se pierde en el corte.
2. **Acción muda o suspenso.** Reconocimiento de acciones y objetos sin depender de una frase hablada.
3. **Misterio o historia con saltos.** Orden de revelación, continuidad e identificación de un salto de tiempo.
4. **Musical o sonido importante.** Audio original en el tramo indicado si la pista está disponible, y mezcla clara durante la voz.

Empezar con cuatro títulos de trabajo y dos de examen. Antes del examen, congelar la memoria de estilo. Analizar cada película reservada como proyecto sin usar su resultado para entrenar esa versión. Comparar cada película por separado. Perder una acción imprescindible o adelantar una revelación clave reprueba ese caso. La evaluación completa incluye dos títulos reservados de tipos distintos, exportación en Windows y revisión del MP4 y del proyecto editable. Cero huecos **accidentales** es un criterio de mezcla. Cortes por minuto, velocidad y apariciones del mapache ayudan a evaluar el ritmo según la escena.

## Pendiente fuera de esta entrega

La selección automática del instante con SigLIP 2 y verificación visual, el entrenamiento y autocorrección de memoria, las cuatro pistas de mezcla, la censura por palabra y la voz final se revisan en sus respectivas entregas. Las comprobaciones sintéticas de esta rama cubren la marca manual y el empaquetado; el montaje completo con dos películas reservadas y la apertura en Kdenlive se validan en el ensayo de producto.
