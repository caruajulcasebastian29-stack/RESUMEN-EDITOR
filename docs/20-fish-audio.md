# Segunda edición con Fish Audio

Claude prepara la medición local en `resumen_editor/cerebro/voz_final.py`.
Codex prepara la copia del texto, la importación, el montaje y la revisión.
El adaptador verifica la huella de la grabación antes de usar los tiempos.

1. Termina el provisional y copia el texto hablado. La guía de interpretación
   se muestra aparte.
2. Importa WAV, MP3, M4A u Opus. El audio se convierte a PCM para medir y montar.
3. Los tiempos utilizables con avisos se montan y quedan señalados por frase en
   su lote. Una frase faltante o sin un intervalo utilizable detiene el montaje.
   Si el alineador detecta texto sobrante separado de las frases, el montador usa
   los límites de corte y del sobrante para retirarlo. Si se cruza con palabras del
   guion, conserva el tramo e indica dónde revisarlo.
4. En acciones imprescindibles, el instante dentro de la nueva voz se mide o se
   confirma escuchando el audio en la app. Para una grosería marcada, se confirma
   el inicio y fin y se aplica el sonido de corte a ese tramo. Las marcas se
   guardan en la grabación pendiente y la app reutiliza la medición al montar.
5. Cada grabación abre una nueva edición con lotes pendientes. La grabación, la
   voz separada y el montaje provisional quedan en ubicaciones distintas. Para
   lotes antiguos, se conserva una aprobación al recomponer si se verifica que
   el archivo, la posición y los lotes vecinos siguen iguales.

El adaptador admite `limites`, `ancla_voz` y `censura_voz` en segundos absolutos.
Se usan para acciones y censura solo cuando hay tiempos medidos o confirmados.
Las pruebas de esta partida usan grabaciones cortas. La comprobación con
películas completas queda para la última partida.
