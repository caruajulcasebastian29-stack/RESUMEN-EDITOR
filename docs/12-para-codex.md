# 12 · Encargo para Codex: revisar la App 2 y proponer mejoras

**Fecha:** 4 de diciembre de 2026 · **Versión publicada:** 0.3.6 · **Dueño:** Jhon

Este documento te pone al día con el proyecto. Te pedimos un **análisis y una lista de mejoras
recomendadas**, sin tocar el código todavía. Jhon decide qué se aprueba y qué no; después se
programa lo aprobado.

---

## 1. Qué es la app y para qué existe

Resumen Labs son dos aplicaciones de escritorio para Windows que hacen resúmenes de películas para
YouTube y TikTok.

| | Repositorio | Qué hace |
|---|---|---|
| **App 1** | `RESUMEN-LABS-` | Trabajo pesado: analiza la película, escribe el guion, narra y entrega un video resumen completo. |
| **App 2** (esta) | `RESUMEN-EDITOR` | Recibe ese resumen y lo **rehace** con el estilo aprendido de canales de referencia, para que no salga aburrido. |

**Canal base del estilo:** @AsíPaso. Otros canales de referencia: @enminutos y FERDAN.

### Las ideas de Jhon, tal como las planteó

1. **La app aprende sola.** Jhon le da videos de referencia y ella estudia todo: cortes,
   transiciones, música, ritmo, ganchos, forma de narrar, tono de voz, cuándo aparece el
   personaje del canal y los «memes». Lo aprendido se guarda en una memoria que crece con cada video.
2. **Entiende el resumen de la App 1**: qué película es, quién es quién y qué pasa en cada toma. La
   narración robótica de la App 1 solo sirve para entender; después se elimina.
3. **Lo rehace**: narración nueva, audio nuevo, cortes ajustados a lo que se dice, transiciones,
   música y apariciones del personaje.
4. **Un solo personaje narrador: un mapache.** Gris, robusto, desaliñado, polo blanco sin mangas con
   manchas de taller y un fósforo en la boca. Tiene dos registros:
   - **Calma:** cuenta la película tranquilo, como a un amigo en la esquina. Es el modo de casi
     todo el video.
   - **Rabia («modo rata»):** solo cuando la escena da rabia (villano abusivo, traición,
     hipocresía). Reclama a gritos y remata con una grosería cortada a la mitad («putama—»). Va
     de 2 a 3 veces por video y nunca en escenas tristes.
   - El acento es una mezcla panameño-peruana de barrio, tomada de dos doblajes en broma que Jhon
     pasó (un gato y una rata).
5. **El mapache aparece de vez en cuando, bien animado**, como el muñeco de FERDAN: a pantalla
   completa en una pausa, con boca y gestos naturales. Nunca como una imagen fija pegada encima.
   Hay 12 poses 3D aprobadas en `recursos/mapache3d/`.
6. **«Memes»** son fragmentos de 3 a 5 segundos de otras películas o series, insertados a pantalla
   completa como reacción. No son stickers.
7. **Entrega por lotes.** Por ejemplo, 20 minutos se entregan en 10 lotes de 2 minutos. Jhon marca
   cada lote con ✓ o ✗ y un comentario opcional. La app rehace solo los ✗, coordinándose con los
   lotes vecinos, y aprende sus gustos. Jhon **no quiere conversar con la IA**.
8. **La voz va al final.** Mientras tanto se usa una voz genérica. Jhon quiere una voz humana,
   expresiva y carismática, descrita con palabras, no elegida de un catálogo robótico.
9. **Lento pero seguro.** Jhon prefiere calidad a velocidad, pero cada proceso debe mostrar que
   avanza.

---

## 2. Reglas que no se negocian

- **Todo gratis.** Si una pieza solo funciona pagando, se descarta.
- **Jhon no es programador.** Nunca abre CMD ni pega comandos. Recibe un instalador
  (`Releases`) o pulsa «Actualizar ahora» dentro de la app.
- **Equipo de Jhon:** ASUS TUF i7-12700H, **RTX 3050 de 4 GB**, 16 GB de RAM, Windows. Solo cabe un
  modelo de IA a la vez en la tarjeta (ver `resumen_editor/turno.py`).
- **Todo en español** sencillo: la interfaz, los mensajes de error y los comentarios del código.
- **Cada proceso largo tiene sus botones:** iniciar, pausar/reanudar, reintentar y cancelar.
  Ninguno debe exigir cerrar y abrir la app.
- **Nada entra como supuesto:** lo que se oye se transcribe o se mide; lo que se ve se mira.
  Ningún modelo opina sobre lo que no pudo percibir.

---

## 3. Lo que ya tiene (versión 0.3.6)

### Interfaz (`interfaz/index.html`, servidor FastAPI en `resumen_editor/servidor.py`)
- **Proyectos:** se suelta el MP4 de la App 1 y corre todo el proceso: entender, limpiar logos y
  autopromoción, escribir el guion, grabar la voz y montar. Tiene pausar/reanudar, reintento
  automático (3 veces) y revisión por lotes con ✓/✗. Exporta para YouTube o TikTok (de 1 a 6 partes)
  con barra de avance y opción de cancelar.
- **Aprender:** estudia videos de referencia. Se puede pausar, reanudar y ver el informe de cada
  video.
- **Su cerebro:** un estudio que convierte las notas y los videos en reglas, con un examen de 24
  preguntas (último resultado: 96 %) y un cuadro de «Pregúntale algo».
- **Personaje:** clips del doblaje (calma y rabia) de los que aprende muletillas, insultos,
  entonación y ritmo.
- **Ayuda:** pausar todo, copiar un informe de fallas y abrir la carpeta de datos.
- **Actualizaciones:** detecta versión nueva, pausa lo que trabaja, actualiza y lo retoma solo.
- **Barras de avance** con el porcentaje y dos decimales al final de cada una.

### Cerebro (`resumen_editor/cerebro/`)
Herramientas locales y gratuitas, una por aspecto:

| Módulo | Qué mide | Herramienta |
|---|---|---|
| `tomas.py`, `cortes.py` | Cortes y tomas | PySceneDetect / FFmpeg |
| `audio.py`, `musica.py` | Separar voz y música; ánimo y género musical | Demucs, librosa |
| `sonidos.py` | Risas, gritos, golpes, efectos cómicos | sherpa-onnx CED (AudioSet, 527 clases) |
| `palabras.py`, `whisper_util.py` | Transcripción con tiempos | faster-whisper |
| `voz.py` | Tono, entonación, velocidad | Praat (parselmouth), librosa |
| `texto_pantalla.py` | Texto en pantalla | RapidOCR |
| `encuadre.py` | Primer plano, plano medio, general | OpenCV YuNet |
| `efectos.py`, `ritmo.py` | Efectos visuales y ritmo de montaje | FFmpeg |
| `imagen.py` | Qué se ve en cada toma | Ollama **qwen2.5vl:3b** |
| `narracion.py`, `comprension.py`, `entender.py` | Narración, comprensión por tramos, mapa de la película | Ollama qwen3:4b-instruct |
| `estudio.py`, `memoria.py`, `conocimiento.py` | Reglas, examen, memoria con búsqueda | Ollama + embeddinggemma |
| `personaje.py` | Perfil del narrador a partir de los clips | Ollama |
| `escribir.py` | Guion nuevo del mapache | Ollama, modelo propio `mapache-editor` |

Los fallos del modelo están tratados en `ia.py`: si responde vacío, escribe texto de más, se cae o
se queda «pensando», la app reintenta cambiando algo. Un trozo que falla se deja en blanco y el
resto sigue.

### Voz (`resumen_editor/voz.py`)
- **Provisional:** voces neuronales de Microsoft Edge (peruana o panameña), con velocidad, tono y
  volumen por frase según la emoción.
- **Opcional:** Gemini TTS (gratis con clave).
- **La voz final no está elegida.**

### Cómo se prueba y publica
- **Banco de pruebas** (`.github/workflows/banco-pruebas.yml` y `pruebas/banco/`): se dispara al
  cambiar `pruebas/pedido.txt`, instala Ollama y los modelos, aplica el parche de
  `pruebas/parches/`, corre las pruebas y, si no hay fallas, guarda en `main`. Los resultados quedan
  en la rama `resultados`.
- **Instalador** (`.github/workflows/instalador.yml`): se dispara al cambiar
  `instalador/version.txt` y publica el instalador y `app.zip` en Releases.
- **Pruebas automáticas:** `probar_controles.py` (28 controles) y `probar_robustez.py` (21 casos con
  un Ollama falso), una exportación real y una prueba real de visión.
- **Ojo:** `instalador/requirements-windows.txt` no se toca, porque cambiarlo obliga a reinstalar
  todo. Las librerías nuevas entran como «complementos» (`resumen_editor/complementos.py`).

---

## 4. Lo que le falta (sabido)

| # | Falta | Detalle |
|---|---|---|
| 1 | **El mapache animado dentro de la app** | Ya hay una prueba en el banco: LivePortrait para animales, cabeza quieta, boca compuesta por máscara (`pruebas/banco/componer.py`). Falta llevarlo a la app, con parpadeo, boca sincronizada con la voz y una pose de frente nítida. Hoy el montaje no lo usa de verdad. |
| 2 | **La voz definitiva** | Humana, expresiva, con el acento descrito, gratis. |
| 3 | **Memes** | La app sabe dónde suelen ir, pero no tiene banco de clips ni forma de insertarlos. |
| 4 | **La App 1 entrega un MP4 cerrado** | Para rehacer un lote con precisión haría falta la carpeta del proyecto (guion, clips, audio por frase). |
| 5 | **Velocidad del estudio** | Un video largo tarda horas. Por ejemplo, «Texto en pantalla» saca un fotograma por llamada a FFmpeg. |
| 6 | **Comprensión global** | A veces inventa (dijo que la narración empezaba a los 120 s cuando no era así). Si no hay voz, debe decirlo. |
| 7 | **Herramienta de diseño** | Para fondos o tarjetas. Stable Diffusion local va lento con 4 GB. |
| 8 | **README desactualizado** | Ya se corrigió el cuadro de estado en esta misma entrega. |
| 9 | **Primer resultado real: 7/10** | Jhon quiere cortes más vivos y profesionales y una narración que indique qué hacer con la imagen: congelar, acercar a un objeto en el instante exacto, pausar para el berrinche. Los congelados con dato curioso son manuales: máximo 2 por película, el asistente propone el lugar y Jhon marca el segundo exacto. |

---

## 5. Lo que te pedimos

1. **Lee el código y los documentos** (`docs/01` a `docs/11`, `estilo/*.json`,
   `resumen_editor/`, `interfaz/`).
2. **Escribe tu análisis** en un archivo nuevo: `docs/13-recomendaciones-codex.md`. Incluye:
   - **Fallas que veas:** errores, partes frágiles, código repetido o muerto, riesgos de seguridad
     o de rendimiento. Para cada una indica archivo, línea y por qué falla.
   - **Mejoras recomendadas,** ordenadas por impacto en la calidad del resumen. Para cada una
     indica qué es, por qué, qué herramienta **gratuita** usarías, si cabe en una RTX 3050 de 4 GB,
     cuánto trabajo es (chico, mediano o grande) y cómo se probaría en el banco.
   - **Opinión sobre lo que falta** (sección 4): qué harías primero y cómo.
   - **Lo que no recomiendas** y por qué. Por ejemplo, ideas que parezcan buenas pero no quepan en
     el equipo o no sean gratis.
3. **No cambies el código todavía.** Solo ese archivo. Jhon aprueba o rechaza cada punto y después
   se programa lo aprobado, con su prueba en el banco.
4. **Escribe en español sencillo:** Jhon lo va a leer.

### Formato sugerido para cada recomendación

```
### R1 · Título corto
- Qué: …
- Por qué: …
- Herramienta (gratis): …
- ¿Cabe en 4 GB?: sí / no / con cuidado
- Esfuerzo: chico / mediano / grande
- Cómo probarlo: …
- Decisión de Jhon: [ ] aprobado  [ ] rechazado  — comentario:
```

Claude y Codex se revisan el trabajo entre sí: lo que propongas, Claude lo va a revisar, y al revés.
