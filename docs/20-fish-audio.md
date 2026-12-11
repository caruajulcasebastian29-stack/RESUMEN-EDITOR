# Segunda edición con Fish Audio

Codex prepara el flujo de copia, importación, montaje y revisión. Claude implementa la
medición local en `resumen_editor/cerebro/voz_final.py`, en su propia rama.
El adaptador de Codex usa los campos `id`, `inicio`, `fin`, `estado`, `avisos`
y `sobrantes` de la medición de Claude. Verifica la huella de la grabación antes
de usar los tiempos. Una frase faltante, repetida o dudosa detiene el render y se
muestra por número. El adaptador admite `limites` y `ancla_voz` opcionales, ambos
medidos en segundos desde el inicio de la grabación completa. Si hay una acción
imprescindible, el segundo de la palabra en la nueva voz tiene que estar confirmado.
En esta primera revisión el alineador de Claude entrega tiempos por frase. La app
puede ajustar cortes con ese dato y solicita revisión si necesita un ancla por palabra.

La edición provisional se conserva. Cada nueva grabación abre una revisión separada,
con lotes pendientes de aprobación. Los tiempos del WAV gobiernan el montaje y se
mantienen las pausas que vienen en la grabación. La comprobación de esta partida
usa dos grabaciones cortas del mismo guion con ritmos distintos. La comprobación
con películas completas queda para la última partida.
