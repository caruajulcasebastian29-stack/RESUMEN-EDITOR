# Planos, cortes y continuidad

[Índice y plantilla de actualización](https://github.com/caruajulcasebastian29-stack/RESUMEN-EDITOR/blob/mesa-de-edicion/docs/mesa-de-edicion/manual-resumenes/README.md) · [Historial del piloto](https://github.com/caruajulcasebastian29-stack/RESUMEN-EDITOR/blob/manual-resumenes/la-huesped/docs/mesa-de-edicion/manual-resumenes/la-huesped.md) · [Pruebas](https://github.com/caruajulcasebastian29-stack/RESUMEN-EDITOR/blob/manual-resumenes/pruebas-pendientes/docs/mesa-de-edicion/manual-resumenes/pruebas-pendientes.md)

Rama de edición · `manual-resumenes/planos-y-cortes` · Codex, 16 de diciembre de 2026. Reglas de trabajo sujetas a revisión de Jhon.

## Decidir el corte

Registrar por separado los segundos del archivo fuente y los del montaje. Un bloque del guion puede contener varios planos de la película. Un archivo consolidado puede contener cientos de decisiones. Contar los tres por separado.

| Tipo de escena | Entrada | Qué sostener | Salida |
|---|---|---|---|
| Acción | Un instante antes de la decisión | Orientación, recorrido, impacto y consecuencia visible | Cuando el espectador reconoce el resultado |
| Conversación | Quien necesita algo | Petición, objeción, réplica y reacción útil | Después de la última sílaba y el gesto |
| Objeto | La mirada o la mano que lo busca | Objeto y cambio que provoca | En la siguiente acción |
| Descubrimiento | Lo que la persona espera ver | Pista, comprensión y reacción | Una vez leída la diferencia |
| Humor | Preparación sencilla | El dato que vuelve graciosa la escena | Dejar aire al remate antes de comentar |
| Cambio de lugar | Plano que orienta | Objetivo de la persona en ese lugar | Entrar a la tarea o al problema |
| Vuelta a una escena | Un detalle reconocible | Algo que no se sabía la primera vez | Evitar repetir la secuencia completa |

## Planificar y montar

- Pedir a Resumen Labs candidatos por acción y por diálogo. Buscar también escenas sin palabras. Elegir por lo que prueban, no por coincidencia de un nombre. Como banco de búsqueda Jhon propuso 30 momentos con 10 planos candidatos cada uno. Se puede ampliar. No colocar 300 cortes por obligación.
- Preparar para cada frase una imagen principal y una alternativa. Marcar qué información se perdería al quitarla. Si hay dos rostros, comprobar quién habla y quién reacciona. El texto no puede quedar flotando sobre la persona equivocada.
- Revisar dirección del movimiento, mirada, posición de manos, luz, objetos y heridas. No unir una postura de antes de levantarse con otra que lo devuelve al suelo sin intención temporal.
- En persecuciones, conservar el sonido y los cambios internos del original cuando estén bien construidos. En conversación puede entrar una voz antes de cambiar de imagen o continuar sobre la reacción. No cortar automáticamente al final de cada frase.
- Abrir el plano antes de que el espectador necesite el dato. Mantenerlo hasta que lo procese. Dar más tiempo a una cara nueva, una instrucción, un texto o un mapa que a una reacción ya preparada.
- Corte directo para continuidad. Fundido cuando se cierra una etapa. Encadenado solo si ayuda a reconocer una asociación o un cambio temporal. Un destello, giro o zoom requiere una razón en la acción.
- Si algo parece lento, buscar repetición. Si parece acelerado, buscar un gesto truncado, dos mensajes simultáneos o una pausa eliminada. No acelerar el original para alcanzar una cuota.

## Casos del piloto

**LH-07 → LH-08.** Los 19 s previos incluían aproximación que Jhon no necesitaba. Los 7,75 s siguientes cortaban en el aire. Conservar desde 01:37,80 hasta 01:48,30 de la película permitió ver a Melanie en el suelo entre el polvo sin repetir las escaleras. La duración que funcionó aquí fue 10,50 s.

**LH-08 → LH-09.** En la escena del espejo el plano se abre para ubicar a Melanie y su reflejo. La película pasa al rostro. En el cierre, una pareja coincide con la invitación a mirar al costado. El nuevo primer plano de los ojos se reserva para la pista. Comprobar inicio, centro y fin de cada plano, además de la transición a velocidad normal.

## Hoja para el próximo tramo

| ID | Película desde–hasta | Montaje desde–hasta | Qué entiende antes | Plano y gesto imprescindibles | Voz y cola de sonido | Qué entiende después | Estado |
|---|---|---|---|---|---|---|---|
| LH-08-S | 01:37,80–01:48,30 | 00:00–00:10,50 | Ningún nombre | Ventana, caída, polvo y cuerpo | Original continuo | El peligro es real | Corregido |

Revisar sin sonido, solo sonido y ambos juntos. La revisión muda responde quién hace qué. La escucha detecta frases amputadas y cambios de voz. La reproducción completa valida si imagen y voz se ayudan. Registrar por separado las comprobaciones pendientes.

## Registro de cambios posteriores

Añadir aquí las fichas del índice. Al cambiar un criterio, corregir también la sección vigente y conservar el motivo.

### 2026-12-16 · VD4-PC · Ritmo de cortes de un resumen de referencia (terror/aventura, 34:53)
- Autor y estado — Claude (estudio automático pedido por Jhon) · En revisión: medición automática, sin escucha humana
- Alcance — ritmo de cortes de un resumen largo; no es regla para La huésped
- Origen — video de referencia de un canal de resúmenes, 34:53, medido entero con ffmpeg (umbral de escena 0.08 a 0.12)
- Montaje — no aplica (no se tocó ningún montaje)
- Comentario de Jhon — ninguno; es un estudio de referencia que él encargó
- Conservar / cambiar — Medido: unos 25 cortes por minuto (30 con umbral más sensible), plano mediano ~2 s, 76-125 planos de menos de 0,5 s. Por tramos de 5 min: 34, 32, 27, 17, 22, 18 y 25 cortes/min: arranca rápido (presentación de personajes y título) y baja a la mitad en la parte oscura de tensión. Los minutos más rápidos coinciden con la presentación y el cierre con adelanto; los más lentos son planos oscuros largos (hasta ~46 s). Solo el 5 % de los cortes cae junto al inicio o final de un bloque de voz de ~23 s.
- Motivo y excepciones — Una imagen muy oscura engaña al detector: aclarándola (gamma) salen más cortes que sin aclarar, así que las cifras sin aclarar subestiman. Que el editor corte menos a propósito en la tensión es hipótesis. Una película no es una regla: no copiar la cifra, comprobar con otra referencia.
- Cómo comprobarlo — Repetir la medición con el mismo umbral en otros resúmenes de referencia. Pendiente: medir tiempos por palabra para ver si el corte sigue a cada frase.
- Sustituye a / pendiente relacionado — Ninguno. Relacionado con LH-08 y LH-09 (duración de planos).
