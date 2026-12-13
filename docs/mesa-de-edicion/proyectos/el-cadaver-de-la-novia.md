# El cadáver de la novia · Hoja de edición del piloto

**Tipo de película:** musical (caso «d» del acuerdo). **Tramo:** gancho y primeros 3 minutos.
**Versión del guion:** v1 de Claude, 12-12-2026. **Audio:** todavía no hay grabación de Fish Audio; todos los tiempos de montaje de la propuesta son estimados.
**Base:** montaje de Resumen Labs `montaje.mp4` (25:45) y su lista de bloques con IDs (`dialogueRevision a08691c1…`). Los archivos quedan en la carpeta de Jhon.

## Registro de entregas

| Autor | Partida | Entrega | Estado |
|---|---|---|---|
| Claude | 2. Guion y gancho | Mediciones del montaje actual, diagnóstico, guion v1 de 0:00 a ~2:52, propuestas de reacción, sonido, mapache y rótulos, y puntos por comprobar | **En revisión** (lista para Codex) |

### Cómo leer los tiempos

- **Comprobado (montaje):** lo medí yo en `montaje.mp4`, con silencios (ffmpeg, −38 dB) y una hoja de fotogramas cada 4 s.
- **Comprobado (Labs):** Resumen Labs lo marcó `confirmed` en su lista. Yo no vi la película original.
- **Estimado (Labs):** Labs lo marcó `dialogue-estimate`, es decir, sacado de los subtítulos.
- **Estimado (Claude):** lo deduje de un fotograma del montaje o del texto. Hay que comprobarlo en la película antes de cortar.
- **Montaje propuesto:** estimado a 185 palabras por minuto. Se vuelve a medir con la grabación real de Fish Audio.

---

## 1. Cómo está hoy el montaje de Labs (0:00–4:12)

En el montaje, cada bloque empieza su narración junto con su imagen. Si la imagen dura más que la voz, queda un silencio.

| Bloque Labs | Montaje (comprobado) | Película | Qué se ve (fotogramas del montaje) | Voz | Silencio al final |
|---|---|---|---|---|---|
| 0 | 0:00–0:12.0 | 545,0–557,0 (Labs comprobado) | Víctor al piano, Victoria | 0:00–~0:11.5 | — |
| 1 | 0:12.0–0:18.5 | 989,0–995,5 (Labs comprobado) | Bosque azul, figura que se levanta | 0:12.0–0:17.3 | 1,2 s |
| 2 | 0:18.5–0:25.1 | 2218,4–2225,0 (Labs estimado) | Victoria sorprendida (0:20) | 0:18.5–0:23.8 | 1,3 s |
| 3 | 0:25.1–0:35.1 | 2040,0–2050,0 (Labs comprobado) | Víctor y la novia en el bosque azul (0:28) | 0:25.1–0:31.4 | 3,7 s |
| 4 | 0:35.1–0:42.1 | 1015,0–1022,0 (Labs comprobado) | **Anillo en la «rama»** (0:36) | 0:35.1–0:40.4 | 1,7 s |
| 5 | 0:42.1–0:45.6 | 1036,0–1039,5 (Labs comprobado) | «Hoy te resumo…» | 0:42.1–0:44.2 | 1,4 s |
| 6 | 0:45.6–1:24.5 | 120,8–159,7 (Labs estimado) | Pueblo, **créditos de la película en pantalla** (0:48–1:12) | 0:45.6–1:12.8 | **11,7 s** |
| 7 | 1:24.5–2:04.7 | 159,7–199,9 (Labs estimado) | Los Van Dort, el carruaje | 1:24.5–1:52.0 | **12,7 s** |
| 8 | 2:04.7–2:46.8 | 216,4–258,5 (Labs estimado) | Los Everglot en su mansión | 2:04.7–2:39.2 | **7,6 s** |
| 9 | 2:46.8–3:28.8 | 515,0–557,0 (Labs comprobado) | La escena del piano | 2:46.8–3:13.7 | **15,1 s** (silencio digital total) |
| 10 | 3:28.8–4:11.8 | 586,0–629,0 (Labs estimado) | Victoria y Víctor hablan | desde 3:28.8 | (fuera de lo medido) |

**Medido en el montaje actual:**
- **Silencio muerto:** 47 s entre 1:12 y 3:29, en cuatro huecos de 7,6 a 15,1 s.
- **Velocidad de la voz:** 152–165 palabras por minuto en el cuerpo. El acuerdo pide ≥ 170 y las referencias van de 184 a 197.

## 2. Diagnóstico: qué conservaría y qué cambiaría

**Conservaría:**
- **El arranque en segunda persona.** FERDAN también abre con la premisa en segunda persona (informe de las 4 referencias, video 4), así que es un recurso aprendido, no un error.
- **Las imágenes del gancho:** el piano, la novia en el bosque, Victoria sorprendida y el anillo en la rama. Son las imágenes correctas para la promesa.
- **El título a los ~0:42.** Cae dentro de la regla de 30 a 50 s.
- **El contenido del cuerpo.** Los Van Dort compran apellido, los Everglot venden apellido, y el piano como único momento sincero. El orden y los hechos se mantienen. Cambio el tono, la longitud y el ritmo.

**Cambiaría, con su motivo:**

| # | Qué falla | Dónde (montaje actual) | Cambio | Qué lo sostiene |
|---|---|---|---|---|
| D1 | La promesa queda abstracta: «elegir entre el futuro y la culpa». Nunca dice lo que pasa: un anillo puesto en la mano de una muerta. | 0:00–0:31 | Gancho nuevo: protagonista, situación, giro con «pero», un dilema sin desenlace y el título. | Imagen del anillo en la rama (película ≈1015–1019) y de la novia (989,0–991,5) |
| D2 | La imagen más fuerte (el anillo en la rama) va con una frase de relleno: «Hijo de su madre, este pelao…». | 0:35–0:42 | La frase del anillo cae justo sobre esa imagen. El arranque de rabia sale del gancho porque no tiene motivo en pantalla. | Regla del acuerdo: «arranques expresivos con motivo» |
| D3 | El gancho adelanta un conflicto de mitad de película: «decirle que todo fue una equivocación». | 0:25–0:31 | Se plantea el dilema sin decir cómo lo enfrenta. | Orden de las revelaciones |
| D4 | Se ven los créditos de la película (productores, guion, dirección). | 0:48–1:12 | Usar imagen de la película fuera de los créditos: el tramo ≈121–150 s queda fuera (estimado). | Fotogramas del montaje 0:48, 0:56, 1:04 y 1:12 |
| D5 | 47 s de silencio muerto. | 1:12, 1:52, 2:39, 3:13 | Recortar cada bloque al largo de su voz. En el piano, ese hueco lo llena el sonido original. | Regla de 0 silencios accidentales |
| D6 | La escena del piano, el corazón de un musical, sale en silencio total durante 15 s. | 3:13.7–3:28.8 | Dejar sonar el piano de la película entre la voz (ver S1). | Película 545,0–552,0 (Labs comprobado, imprescindible) |
| D7 | La misma salida de tema dos veces en 3 minutos: «En fin, sigamos» y «Ya, ya, sigamos». | ~1:50 y ~4:10 | Cada retorno distinto o ninguno. | Pedido de Jhon: frases variadas, no siempre «seguimos» |
| D8 | Falta el título en broma. | 0:42 | Agregarlo junto al título. | Acuerdo, medida «Título» |

## 3. Guion v1 (lo que Jhon pasaría a Fish Audio)

La columna **Intención** es para dirigir la voz: no se lee. El texto hablado es solo el de la columna **Texto**.

| ID | Texto | Intención | Película (imagen) | Imprescindible | Montaje propuesto (estimado) |
|---|---|---|---|---|---|
| G1 | Imagínate estar a un día de casarte con alguien que eligieron tus papás… y que justo ahí, por fin, te enamores de verdad. | Calma, cómplice | 544,5–552,5 (Labs comprobado; requerido 546–549) | — | 0:00.0–0:07.5 |
| G2 | Así que te vas solito al bosque a ensayar los votos, te salen perfectos, y le pones el anillo a lo que parece una rama… | Narra tranquilo, deja la frase en suspenso | ≈960–972 votos (Labs estimado) + ≈1015,0–1019,0 anillo (Claude estimado; visto en el fotograma 0:36 del montaje) | **El anillo debe verse cuando la voz dice «anillo»** | 0:07.8–0:15.9 |
| G3 | …pero esa rama era el dedo de una muerta. | Golpe seco, más lento | 989,0–991,5 (Labs comprobado, requerido) | **Sí.** Comprobar que en ese tramo se ve la mano o el dedo de la novia. | 0:16.4–0:19.3 |
| G4 | Y ahora estás casado con ella. | Pausa antes, seco | 2040,0–2050,0, recortar a ~2 s (Labs comprobado; en el fotograma 0:28 se ven los dos) | — | 0:20.1–0:22.0 |
| G5 | Con una novia viva que te espera arriba, una esposa muerta que te adora abajo y un forastero muy raro rondando la boda. | Enumerando, sube la tensión | ≈2219–2221 Victoria (Labs estimado; en el fotograma 0:20 se ve sorprendida) + ≈2045–2048 la novia + ≈840–844 Barkis sonriendo (Claude estimado, dentro de 837,3–867,6 de Labs) | Cada personaje entra con su palabra | 0:22.4–0:29.9 |
| G6 | ¡Ayala vida, pelao! ¿Y cómo sales tú de esa? | Arranque corto, con motivo: el lío ya se entendió | Víctor confundido, ≈1019–1022 (Claude estimado; por comprobar) | — | 0:30.2–0:33.1 |
| G7 | Hoy te resumo El cadáver de la novia. | Calma, presentación | 1036,0–1039,5 (Labs comprobado; requerido 1038–1039, final) | Título | 0:33.5–0:36.1, y tarjetas hasta 0:39.1 |
| C1 | La historia arranca en el pueblo, con los papás de Víctor camino al ensayo de la boda. Faltan diez minutos y la señora Van Dort está que no se aguanta: todo tiene que salir perfecto, cada detalle en su sitio, nada fuera de lugar. Le da órdenes a todo el mundo. Pero fíjate en una cosa: no lo hace por amor al hijo. | Conversado, ritmo ágil | ≈150–170 (Claude estimado: después de los créditos), dentro de 120,8–199,9 de Labs | Sin créditos en pantalla | 0:39.1–0:59.5 |
| C2 | Para ella, casar a Víctor es el boleto para subir de clase. Lo dice clarito: van a estar en lo alto de la sociedad, cenando con la realeza. O sea, tienen plata, pero no tienen apellido, y lo quieren comprar con el hijo. El pelao no se casa: lo están invirtiendo. ¡Qué descaro, oye! | Indignación que va creciendo; el remate sube | ≈172–190 (Labs estimado 159,7–199,9; en los fotogramas 1:24–2:04 se ve a los Van Dort) | — | 1:00.0–1:17.6 |
| C3 | Del otro lado del pueblo, en la mansión de los Everglot, la cosa no está mejor. Lady Everglot dice que es un día horrible para una boda, que no podría ser peor. Y el marido, serio, le contesta que claro que podría: los Van Dort podrían ser nobles en la ruina, sin un centavo… como ellos dos. Ahí está la vaina: unos tienen plata sin apellido, los otros apellido sin plata, y a los novios nadie les preguntó nada. | Irónico, pausa antes de «como ellos dos» | ≈220–246 (Labs estimado 216,4–258,5; en los fotogramas 2:04–2:44 se ve a los Everglot) | Lord Everglot cuando dice «claro que podría» (por ubicar) | 1:20.7–1:46.3 |
| C4a | Y entonces pasa lo único bonito del día. Víctor llega temprano a la mansión, ve un piano en la sala oscura, se sienta y empieza a tocar, bajito, como para él solo. Victoria lo escucha, se asoma y se va acercando… | Se suaviza la voz | 515,0–528,3 (Labs comprobado 515–557) | — | 1:46.8–2:00.1 |
| — | *(sin voz: suena el piano de la película)* | — | **545,0–552,0** (Labs comprobado, requerido) | **Sí** | 2:00.3–2:07.3 |
| C4b | …y terminan tocando juntos, sin que nadie les diga qué hacer. | Bajito, cálido | 552,0–557,0 (Labs comprobado) | — | 2:07.3–2:10.8 |
| C5 | Victoria le propone que se llamen por el nombre, y el pobre Víctor se queda frío: «¿Victoria?». Ella, toda tierna, le cuenta que desde niña soñaba con casarse enamorada de verdad, y después se ríe de sí misma. Y Víctor, en vez de decirle algo bonito, se enreda: que sí, que no, que cielos, que perdón. ¡Víctor, la muchacha te está abriendo el corazón y tú pidiendo disculpas! | Divertido; el reclamo final con fuerza | 586,0–629,0 (Labs estimado, srt-100 a srt-114) | Cara de Víctor cuando dice «¿Victoria?» | 2:11.2–2:33.3 |
| C6 | En pleno ensayo se aparece un tipo que nadie conoce: Lord Barkis. Dice que es malo para las fechas y que por eso llegó antes. Lady Everglot pregunta si es pariente, el marido ni se acuerda… y aun así le traen una silla. Gente confiada. Tú quédate con esa cara. | Desconfiado, más lento al final | 719,5–746,0 (Labs estimado, srt-141 a srt-146) | La cara de Barkis con «esa cara» | 2:35.8–2:52.0 |

**Velocidad prevista:** unas 185 palabras por minuto, entre los 170 del acuerdo y las referencias. **Silencios:** solo los marcados (título, mapache y piano).
**Revelaciones:** el gancho cuenta la premisa (el anillo y la novia muerta) y presenta a Barkis como alguien raro, sin decir quién es. C6 lo deja sospechoso con «quédate con esa cara», en lugar del «va a dar problemas» de Labs.
**Panameñismos** («ayala vida», «pelao», «la vaina», «oye»): pocos y con motivo. Jhon decide si suenan naturales.

## 4. Propuestas con segundos y motivo

| ID | Tipo | Cuándo (montaje estimado) | Película | Motivo | Base |
|---|---|---|---|---|---|
| S1 | Sonido original | 2:00.3–2:07.3, sin voz | 545,0–552,0 (Labs comprobado) | En un musical, la música de la escena cuenta la emoción mejor que la voz. Además llena el hueco más largo del montaje actual. | Labs lo marcó como imprescindible. 7 s, por debajo del máximo de 10 s. |
| S2 | Decisión de Jhon | — | — | Labs ya usa audio original en 2 bloques (película 1039,5–1044,5 y 4100,8–4106,1). Con S1 serían 3, y la regla de Jhon dice 1 o 2 por película. Opciones: (a) S1 reemplaza uno de los dos de Labs; (b) el piano suena de fondo bajo la voz y no cuenta como momento de audio original; (c) Jhon acepta 3 por tratarse de un musical. Yo recomiendo (a) o (c). | Regla del 04-12-2026 |
| S3 | Mismo plano dos veces | 0:00 y 2:00 | 545–557 | El piano aparece en el gancho y en el cuerpo. El sonido va en la segunda aparición: en el gancho, solo imagen bajo la voz. | Regla de mapa de sonido |
| R1 | Aguantar reacción | Dentro de C5, ~2:14 | ≈590–596 (Claude estimado; dentro de srt-100) | Víctor congelado al decir «¿Victoria?» es el chiste de la escena: 1,5–2 s sobre su cara, sin cortar. | Regla: «deja respirar las reacciones que cuentan algo» |
| R2 | Aguantar reacción | Dentro de C3, ~1:35 | Por ubicar entre 216 y 258 | La cara seria de Lord Everglot al decir «claro que podría» sostiene la ironía. | Fotogramas 2:04–2:28 del montaje: se le ve en primer plano |
| M1 | Mapache | 1:18.2–1:20.7 (2,5 s) | — | Furioso o indignado después de «¡Qué descaro, oye!»: la rabia tiene motivo, unos padres que usan al hijo. | Máximo 3 por minuto; nunca en el gancho |
| M2 | Mapache | 2:33.8–2:35.8 (2 s) | — | Mano a la cara o explicando, después de «tú pidiendo disculpas»: remata la torpeza de Víctor. | Ídem |
| T1 | Título y título en broma | 0:33.5–0:39.1 | Sobre 1036–1039,5 | «EL CADÁVER DE LA NOVIA» y, en broma: «o cómo comprometerte por accidente con una muerta». | Acuerdo: entre 30 y 50 s |
| T2 | Rótulo | Con la primera mención de cada uno en la voz | — | «Víctor» (C1), «Victoria» (C4a), «Lord Barkis» (C6). Solo el nombre. | Pruebas del PR #13: el canal 4.4 pone los rótulos a ±1,2 s de la primera mención |
| T3 | Tarjeta de lugar | Inicio de C3, ~1:21 | — | «MANSIÓN EVERGLOT»: la historia cambia de casa. | Tarjeta de lugar al cambiar de sitio |
| X1 | Censura | — | — | El guion v1 no lleva palabras para censurar. «Hijo de su madre» sale del gancho (D2). | — |

## 5. Para que Codex compruebe (partida 3)

1. **989,0–991,5:** ¿se ve la mano o el dedo de la novia? En el fotograma 0:12 del montaje se ve algo oscuro en el bosque azul, pero no queda claro. Si no se ve, buscar el instante en que la mano agarra la de Víctor.
2. **Anillo en la rama:** el inicio y el fin exactos en la película. El fotograma 0:36 del montaje lo muestra; por la cuenta de bloques sería ≈1015,9 s.
3. **Créditos de la película:** dónde terminan. Por los fotogramas del montaje, ≈121–150 s. C1 debe usar imagen sin texto.
4. **Corte 528,3 → 545,0 en el piano:** que el salto no rompa la continuidad. Victoria se acerca y luego ya están tocando juntos.
5. **R1 y R2:** el segundo exacto de la cara de Víctor («¿Victoria?») y de la de Lord Everglot.
6. **Barkis sonriendo** para G5: ≈840–844 está estimado.
7. Qué bloque de audio original de Labs reemplazaría S1, si Jhon elige la opción (a).

## 6. Reglas candidatas (sirven para cualquier película)

Cada una se probó en **1 película** (esta). Se confirman o se retiran según el acuerdo.

1. **Gancho:** protagonista o «tú», la situación, un giro con «pero» y un dilema sin desenlace, antes del título (30–50 s). La frase del giro cae sobre la imagen que lo prueba.
2. **Sin arranques de rabia en el gancho** salvo que la imagen ya muestre el motivo.
3. **Recortar cada imagen al largo de su voz.** Si una escena necesita más tiempo, ese tiempo lo llena un sonido de la película, una reacción o el mapache. Nunca silencio.
4. **Musical o escena guiada por sonido:** la música de la escena va en una pausa propia y sin voz. Cuenta dentro del límite de audio original, salvo que Jhon decida otra cosa.
5. **Plano repetido** entre el gancho y el cuerpo: suena solo en el cuerpo.
6. **Nada de créditos ni texto de la película en pantalla.**
7. **Retornos variados:** el mismo «sigamos» no se repite en 3 minutos.
8. **El mapache entra después de una frase con motivo:** rabia justificada o torpeza de un personaje. Nunca en el gancho y como mucho 3 veces por minuto.
