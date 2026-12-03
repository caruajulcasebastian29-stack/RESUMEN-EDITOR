# Resumen Editor en Windows

## Preparación

La app ejecuta FFmpeg, FFprobe y Rhubarb desde su instalación. Ollama usa los modelos locales
configurados en Ajustes. Para una instalación nueva, la voz inicial es Piper en español. La
primera generación descarga ese modelo y las siguientes lo reutilizan. La
voz es provisional hasta aprobar una interpretación para el mapache.

| Herramienta | Uso |
| --- | --- |
| FFmpeg | Corta imagen sin audio original, compone y exporta. |
| FFprobe | Comprueba pistas y duración antes de validar la salida. |
| sherpa-onnx con Whisper | Transcribe referencias. Con un modelo exportado con atención mide límites de palabras. El motor Piper aporta sus propios límites de segmento y el registro identifica el método usado. |
| Ollama | Analiza referencias y redacta el guion en la PC. |
| TransNet V2 | Detecta cortes en referencias y en proyectos que solo entregan un MP4. |
| OpenCV y YuNet | Revisa caras en muestras antes de intentar colocar al mapache en una esquina superior. |
| Rhubarb | Produce tiempos de boca para la animación de poses 2D. |
| Blender | Herramienta opcional para desarrollar una versión con rig y preparar planos 3D. |
| Piper | Produce una voz provisional local. |
| OpenTimelineIO | Define las pistas y los tiempos del proyecto editable. |
| Kdenlive | Abre la línea de tiempo OTIO después de descomprimir sus medios. |
| Microsoft Clipchamp | Permite revisar o retocar el MP4 con las funciones del plan gratuito. |

## Importar y revisar

En **Nuevo resumen**, abre **Importar paquete de Resumen Labs**. Selecciona el MP4 final de Labs,
su plan de montaje JSON, el WAV provisional y el guion. Si tienes los cortes mudos ya unidos
puedes seleccionarlos como un MP4. La app puede crear esa pista a partir de la imagen del resumen.
El mapa de voz es opcional y se comprueba contra el identificador de voz del montaje.
Si Labs entrega `montage-result.json`, selecciónalo para comprobar además que la revisión
del plan es la que se usó al publicar el MP4.

El plan aceptado es la estructura v1 de Labs a 30 fps, con `clips[].frameStart`, `frames`,
`sourceStart`, `evidenceStart`, `evidenceEnd`, `text` y `paragraphId`. Si el JSON incluye
`plan` como propiedad exterior, la app usa esa propiedad. Se comprueba la continuidad de los
cuadros y la correspondencia temporal entre el video, la voz y el mapa. La película, la narración
provisional y la línea de tiempo de montaje conservan sus tiempos separados.

La aplicación copia el material que importa. Después muestra el diagnóstico con las observaciones
ubicadas en el MP4. **Ver momento** lleva al fotograma correspondiente. **Aprobar diagnóstico y
continuar** inicia el guion y la voz. Si una reescritura necesita más imagen de la disponible,
abre **Guion del mapache**, acorta la frase y pulsa **Reanudar**.

## Enseñar con ejemplos

En **Aprender**, elige el foco del estudio y selecciona uno o más MP4. Se analizan por turnos.
En **Videos estudiados**, abre **Ver lo aprendido** para revisar las técnicas con su fuente y sus
tiempos. **Usar** incorpora la técnica a la guía que recibe el guionista. **Descartar** y
**Dejar pendiente** la retiran de la guía.

La pestaña **Personaje** recibe clips usados para estudiar la forma de interpretar. Las referencias
de edición aportan técnicas. Los clips usados como ejemplo no se insertan en los proyectos.

## Apariciones del mapache

El personaje tiene ocho vistas de cuerpo entero y cuatro expresiones de actuación. El editor
compone sus renders con alfa y sincroniza la boca desde el WAV del proyecto. Los comentarios
breves usan una vista a tres cuartos orientada hacia la acción. El detector de caras tiene que
encontrar una esquina superior despejada antes de añadir el personaje.

Los reclamos y remates usan un plano propio con iluminación cálida y fría, una sombra suave
y un acercamiento de cámara. El montaje vuelve a la acción en el mismo punto previsto.
En **Ajustes**, activa **Mostrar al mapache** para renderizar las apariciones que indica el guion.

## Pausa, reanudación y exportación

- Usa **Pausar** para detener el trabajo en el siguiente punto seguro. Al reabrir, **Reanudar**
  comprueba las piezas que quedaron guardadas y rehace las que faltan o cambiaron.
- Si cambias una exclusión o una frase, reanuda para que el resultado vuelva a representar la
  versión actual del proyecto. La última salida válida se conserva ante un error de render.
- Usa **Exportar MP4, voz y línea editable**. Descomprime `linea-de-tiempo.zip` con toda su carpeta
  `medios` y abre `montaje.otio` en Kdenlive. La línea conserva los límites de las tomas y los
  insertos. El material visual tiene los efectos y rótulos ya compuestos. La voz va en una pista separada. Los intervalos originales
  se conservan en los metadatos de las piezas.

## Comprobaciones de código

GitHub Actions ejecuta **Verificar Resumen Editor** en Windows y Linux sobre la rama de trabajo.
La prueba usa videos y audios de prueba generados localmente y comprueba la importación, los
límites de corte, las exclusiones, la regeneración de una voz dañada, la conservación de un
render previo y la entrega editable. Windows comprueba además el ejecutable de Rhubarb.
Después de las pruebas, el trabajo **instalador** construye un ejecutable en Windows y lo
guarda como `ResumenEditor-Instalador-Prueba` en la misma corrida de GitHub Actions.

Para correr la misma batería desde un checkout con las dependencias del instalador y FFmpeg en
el PATH:

```powershell
python -m unittest -v pruebas.test_flujo_editor
```

El render con material de producción, la aprobación artística de la voz y una prueba de duración
normal de 25 a 30 minutos se validan separadamente del banco automático.
