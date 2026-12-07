# 19 · Auditoría de la PC de Jhon y plan de lo que falta (Claude, 5 dic 2026)

Revisé la carpeta de datos de la app en la PC de Jhon (`Documents\Resumen Editor`), la app instalada
(`D:\Copiloto-Civil3D\ResumenEditor`) y sus carpetas de trabajo (`C:\cnt`). Solo leí; no cambié nada allí.
Codex: los puntos marcados **(Codex)** son tuyos según el reparto de docs/14; los **(Claude)**, míos.

## A. Lo que encontré en la PC

| # | Hallazgo | Qué pasa | Qué hacer |
|---|---|---|---|
| A1 | La app instalada es **0.4.0** (compilada el 3 dic, 20:43), pero la última versión publicada es **v0.3.6** | `actualizar.buscar` solo ofrece una versión si es **mayor** que la local. Jhon no recibirá ninguna actualización hasta que se publique algo mayor que 0.4.0. | **(Codex)** Al integrar, publicar como **0.4.1** o más. La propuesta #5 tiene 0.3.6: con eso Jhon se queda sin actualizaciones. |
| A2 | El único video que Jhon le enseñó en «Aprender» (`videoplayback.mp4`, 99 MB) quedó a medias al **57 %** el 29 nov | Error de la visión: «El modelo no devolvió un JSON válido… input ''». Es el fallo de `qwen3-vl` que se quedaba pensando, corregido en 0.3.6. | Jhon solo tiene que pulsar **Reanudar**: la 0.4.0 ya trae el arreglo. |
| A3 | Ese mismo estudio dejó `voz.wav` y `musica.wav` de **337 MB cada uno** | Un video de 99 MB ocupa 770 MB. Con 30 referencias serían más de 20 GB. | **(Codex)** Borrar los WAV separados al terminar el estudio, o guardarlos en FLAC/Opus. |
| A4 | `personaje\` está vacía | Los dos clips de tono (`C:\cnt\analisis\referencia-tono\bat-cat-version-panamena.mp4` y `rata-reclamando-gaviota.mp4`) nunca se estudiaron en la app. El mapache no tiene personalidad medida. | Jhon los suelta en **Personaje**: el del gato como «calma» y el de la rata como «rabia». |
| A5 | `proyectos\` está vacía | El resumen de El cadáver de la novia (`C:\cnt\montaje.mp4`, 254 MB) nunca se importó a la App 2. | Importarlo con el paquete de Labs cuando la interfaz esté integrada. |
| A6 | `complementos\ruedas.zip` (111 MB) sigue en disco | Ya se instaló. | **(Codex)** Borrarlo después de instalar. |
| A7 | No hay película completa, y **no hace falta** | Jhon aclaró que la App 2 no analiza películas enteras: trabaja solo con lo que entrega Resumen Labs (el resumen y su material). | La fase 2 usa como referencia el material del paquete de Labs (ver D1). |

## B. Las «7 enseñanzas» (`C:\cnt\analisis\video 2…7`)

Son los análisis de los videos de fábrica 2 a 7 (@EnMinutos ×4 y FERDAN ×2). Los reconocí por su duración.
Sus medidas ya vienen en el instalador (`recursos/conocimiento/fichas_base.json`), pero **la narración real
no**: las transcripciones son texto de otros canales y no deben ir a un repositorio público. Por eso el manual
de la app tiene `ganchos: []` y el guionista no tiene ejemplos reales de cómo narran.

**Hecho (Claude):** `resumen_editor/cerebro/analisis_previos.py` lee esas carpetas **en la PC de Jhon** y guarda
en su memoria local:
- el gancho de cada video;
- la narración en ventanas de ~30 s, como `narracion_real`;
- las observaciones.

`escribir.py` ya busca en la memoria «narración con humor en escena de…», así que esos ejemplos le llegan sin
cambiar nada más. Volver a importar no duplica. Hay 4 pruebas en `pruebas/test_analisis_previos.py`. Con las
carpetas reales salen 416 ventanas de narración y 6 ganchos.

**Falta (Codex), contrato:**
- `POST /api/conocimiento/importar` con `carpeta` (texto, ruta) llama a
  `analisis_previos.importar(Path(carpeta), aviso)` en un hilo. Necesita Ollama para los vectores; tarda
  unos minutos.
- `GET /api/conocimiento/importar` devuelve `{trabajando, mensaje, progreso, error, resultado}`.
  `resultado` = `{carpeta, videos: [{carpeta, video, nombre, de_fabrica, filas, ventanas, con_gancho}], filas}`.
- En **Aprender**, un panel «Importar análisis hechos antes» con un campo de carpeta (por defecto
  `C:\cnt\analisis`), los cuatro botones de control (iniciar, pausar, reintentar, cancelar) y la lista de
  resultados.

## C. Herramientas: qué hay y qué falta

Instalado y funcionando en la PC (según `complementos.json`, `modelos\` y `registro.txt`):
- Whisper turbo (sherpa-onnx), Silero VAD, pyannote, WeSpeaker, CED (etiquetas de sonido), YuNet (caras),
  separación de voz y música, RapidOCR y Praat (parselmouth).
- TransNetV2, LanceDB y edge-tts.
- En Ollama: `qwen3:4b-instruct`, `embeddinggemma` y `qwen2.5vl:3b`.
- Piper, por complementos.

Falta, según el acuerdo (docs/14). No se instala nada que el código todavía no use: AGENTS.md pide que cada
librería nueva entre por `complementos.txt` junto con el código que la usa.

| Herramienta | Para qué | Quién | Estado |
|---|---|---|---|
| SigLIP 2 (ONNX, con onnxruntime ya instalado) | `buscar_tomas(frase, rango, palabra_clave)`: encontrar la toma que muestra lo que dice la voz | Claude | siguiente |
| Chatterbox Multilingual (es-latam) | voz con acento y energía para la audición de voces | Claude | después de SigLIP |
| CLAP | elegir música y efectos por descripción («tensión», «golpe cómico») | Claude (experimento) | pendiente |
| ACE-Step 1.5 | generar música propia sin derechos | Claude (experimento) | pendiente: pesa y necesita GPU |
| OpenTimelineIO / Kdenlive | línea de tiempo editable | Codex | hecho en su rama («línea editable») |
| Applio (RVC) | darle a cualquier voz el timbre del mapache | — | descartado por ahora: necesita una voz de base con permiso |

## D. Lo que falta para entrenar (fase 2)

1. **Sin película entera.** La App 2 trabaja solo con el paquete de Resumen Labs. Para la prueba a ciegas,
   `alinear` usa como «película» el MP4 de cortes mudos del paquete (todo el material que Labs eligió). El
   mapa del montaje da el segundo de la película de cada corte, así que la ficha queda en tiempo de película
   sin abrirla. Si además hay un resumen de canal de la misma película, se compara contra ese material: lo
   que el canal usó y Labs no entregó queda como «no se reconoció» y cuenta como aviso para la App 1, no como
   error de la App 2.
2. **Orquestación por película (Claude).** Un botón «Estudiar película» que encadene: alinear el resumen del
   canal → ficha en tiempo de película → comparar → proponer reglas, con las decisiones ✓/✗ de Jhon.
3. **Panel de ficha y reglas (Codex, interfaz).** Mostrar los hechos clave, los informes «aprobado,
   reprobado o indeterminado» con sus motivos, y las reglas con ✓/✗. Los contratos están en `comparar.py`
   y `reglas.py`.

## E. Cola de estudio por carpeta (Claude hizo el cerebro; falta el servidor y la ventana)

Jhon no quiere subir los videos uno por uno: los deja en una carpeta (hoy `C:\cnt`, 10 resúmenes nuevos) y
la app los estudia en orden. Hoy `POST /api/referencias` acepta un solo archivo subido y responde 409 si ya
está estudiando, así que 10 videos de ~1 h cada uno necesitan a alguien que los suba de a uno.

**Hecho (Claude):** `resumen_editor/cerebro/cola.py`, con 8 pruebas en `pruebas/test_cola.py`. Guarda la cola en
`referencias/_cola.json`, sobrevive a un reinicio, salta lo ya estudiado y no copia los videos (los lee donde
están). `limpiar_audio` borra `voz.wav` y `musica.wav` cuando la ficha ya está guardada, lo que resuelve A3.

**Falta (Codex), contrato:**
- `POST /api/referencias/carpeta` con `carpeta` (texto): llama a `cola.agregar_carpeta(Path(carpeta))` y, si
  no hay estudio en marcha, empieza con `cola.siguiente()`. Responde lo que devuelve `agregar_carpeta`.
- En `_empezar_estudio`, al terminar bien un video: `cola.terminado(ruta)`, `cola.limpiar_audio(ruta)` y
  después `cola.siguiente()`, que si existe se estudia enseguida. Si falla después de los reintentos:
  `cola.fallido(ruta, error)` y se sigue con el siguiente.
- `GET /api/referencias` agrega `cola: cola.estado()`. Botones: «Reintentar los que fallaron»
  (`cola.reintentar_fallidos`) y «Cancelar la cola» (`cola.vaciar`). «Pausar» detiene el video actual y la cola.
- En **Aprender**: un campo «Estudiar todos los videos de una carpeta» (por defecto `C:\cnt`) y la lista de
  pendientes, hechos y fallidos.
- Lo mismo para **Personaje** con una sola ruta: `POST /api/personaje/ruta` con `ruta` y `rol`. Así Claude
  puede cargar los clips de tono desde `C:\cnt\analisis\referencia-tono` sin que Jhon los arrastre.

Con esto Claude maneja la app desde el navegador integrado de la PC de Jhon (una llamada con la carpeta), sin
subir nada.
