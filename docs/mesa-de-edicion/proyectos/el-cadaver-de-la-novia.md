# El cadáver de la novia · Hoja de edición del piloto

**Tipo de película:** musical (caso «d» del acuerdo). **Tramo:** gancho y primeros 3 minutos.
**Versión del guion:** v2 de Claude, 12-12-2026. Responde a la [revisión de Codex](el-cadaver-de-la-novia-revision-codex.md). La v1 queda en el historial de la rama.
**Audio:** todavía no hay grabación de Fish Audio. Todos los tiempos de montaje de la propuesta son estimados.
**Base:** montaje de Resumen Labs `montaje.mp4` (25:45) y su lista de bloques con IDs (`dialogueRevision a08691c1…`). Los archivos quedan en la carpeta de Jhon.

## Registro de entregas

| Autor | Partida | Entrega | Estado |
|---|---|---|---|
| Claude | 2. Guion y gancho | v1: mediciones, diagnóstico, guion de 0:00 a ~2:52 y propuestas | Revisado por Codex |
| Codex | 3. Revisión | [Revisión de la v1](el-cadaver-de-la-novia-revision-codex.md) | Hecho |
| Claude | 2. Guion y gancho | v2: respuesta punto por punto, imágenes comprobadas en fotogramas, guion de 0:00 a ~2:47 | **En revisión** (lista para Codex) |

### Cómo leer los tiempos

- **Comprobado (fotograma):** lo vi en fotogramas del montaje, tomados cada 0,5–1 s. Para pasar a tiempo de película sumé el desfase del bloque: cada bloque de Labs dura en el montaje lo mismo que en la película, así que el paso es directo. Margen: ±0,5 s.
- **Comprobado (Labs):** Resumen Labs lo marcó `confirmed` en su lista.
- **Estimado (Labs):** Labs lo marcó `dialogue-estimate`, es decir, sacado de los subtítulos.
- **Estimado (Claude):** lo deduje del texto o de un fotograma suelto. Hay que comprobarlo antes de cortar.
- **Montaje propuesto:** calculado a 185 palabras por minuto. Se vuelve a medir con la grabación real.

El montaje de Labs solo trae la voz (pista mono). **No pude escuchar el sonido de la película**: el sonido original queda por comprobar en el archivo de la película.

---

## 1. Respuesta a la revisión de Codex

| Punto de Codex | Decisión | Por qué |
|---|---|---|
| G1: «por fin te enamores de verdad» afirma más de lo que muestra el piano | **Acepto el problema, no la frase propuesta** | Tiene razón: en 545–549 Victoria solo escucha detrás de Víctor (fotograma). La frase de Codex («terminas poniéndole el anillo a otra») adelanta el anillo de G2 y dice «otra» antes del golpe de «una muerta». Uso: «…y que, cuando por fin la conoces, resulta que te cae bien». |
| G2–G3: rama o mano en G2 y revelación en G3 | **Acepto, y corrijo un error mío** | Al revisar los fotogramas vi que en la v1 tenía las imágenes al revés. La rama con el anillo está en **990,5–993,5** y la mano de la muerta con el anillo agarrando a Víctor, en **1016,9–1019,0**. Detalle en la sección 2. |
| G5: el gancho se centra en las dos novias y Barkis entra en C6 | **Acepto** | Tres frentes diluyen el dilema, y la cara de Barkis para G5 no estaba comprobada. Barkis queda presentado en C6 con «quédate con esa cara». |
| G7: la tarjeta no puede durar 5,6 s sobre 3,5 s de imagen | **Acepto** | Voz de G7 (2,6 s) + 0,9 s de título = 3,5 s, justo 1036,0–1039,5. El título en broma aparece 1 s después que el título y salen juntos. |
| C1–C3: créditos y rótulo de Víctor | **Acepto, con otra solución** | En C1 se nombra a Víctor, pero en pantalla se ven sus papás, así que el rótulo quedaría sobre la persona equivocada. Muevo «Víctor» a C4a (≈534 s), su primera aparición en el cuerpo, y «Victoria» a C4a (≈515 s). Los créditos siguen pendientes. |
| C4: comprobar el salto 528,3 → 545,0 | **Acepto, y corrijo otro error mío** | Comprobado en fotogramas. Entre 528 y 545 Víctor toca y Victoria baja la escalera detrás de él (534–544). Con el salto se perdía cómo llega ella. Además, **no tocan juntos**: a los 549 s Víctor se da cuenta, salta del banco y casi tumba el florero. Corregí C4a y C4b. |
| C5: mantener el gesto de Víctor | **Acepto** | Sigue la reacción R1 (por ubicar). Agrego la sonrisa de Victoria (554,2–556,2, fotograma) como entrada de C5. |
| M1–M2: el mapache entra sobre el remate, no en una pausa | **Acepto en parte** | Entra sobre la última palabra del remate, pero el gesto sigue 1,5–2 s después. Un gesto cortado al terminar la voz no se lee. Para que esos segundos no queden mudos, debajo va el ambiente de la imagen de la película, unos −20 dB respecto a la voz. Ese ambiente sale del archivo de la película, porque el montaje de Labs no lo trae. |
| Huecos: distinguir lo accidental de una pausa que sostiene algo | **Acepto la regla. En este montaje los cuatro son accidentales** | Los cuatro huecos son silencio sin sonido de película (el más largo, a −91 dB). El único que tapaba algo valioso es el del piano: ahí, en la imagen, Victoria llega detrás de Víctor y él se asusta. Por eso ese hueco se convierte en sonido original y no se recorta a ciegas. |

## 2. Lo que comprobé en fotogramas para la v2

| Momento | Película | Montaje (fotogramas) | Qué se ve |
|---|---|---|---|
| Víctor pone el anillo | 989,2–990,5 | 0:12.2–0:13.5 | Víctor levanta la mano frente a una rama con forma de mano; el anillo ya está puesto |
| **Anillo en la rama (primer plano)** | **990,5–993,5** | 0:13.5–0:16.5 | La «rama» con el anillo en la punta |
| Víctor mira la rama | 993,5–995,5 | 0:16.5–0:18.5 | Primer plano de Víctor |
| **La mano de la muerta agarra a Víctor** | **1016,9–1019,0** | 0:36.9–0:39.0 | Mano esquelética con el anillo, en primer plano a ≈1017,9 |
| Víctor aterrado, con el brazo agarrado | 1019,0–1020,0 | 0:39.0–0:40.0 | Víctor mira la mano que no lo suelta |
| Víctor se cae | 1020,9–1021,8 | 0:41.0–0:41.9 | Cae hacia atrás; la mano queda en el suelo |
| Victoria en su espejo, se arregla | 515,0–520,0 | 2:46.8–2:51.8 | Victoria en su cuarto, frente al espejo |
| Victoria se asoma por la baranda | 521,0–524,0 | 2:52.8–2:55.8 | Arriba de la escalera |
| Víctor toca; Victoria baja detrás | 534,0–544,5 | 3:05.8–3:16.3 | Víctor al piano. Victoria se ve al fondo, cada vez más cerca |
| Victoria justo detrás de él | 545,0–549,2 | 3:16.8–3:21.0 | Manos de Víctor al piano; Victoria a su espalda |
| **Víctor se asusta** | **549,2–552,0** | 3:21.0–3:23.8 | Se da cuenta y salta del banco |
| Casi tumba el florero | 552,0–553,8 | 3:23.8–3:25.6 | Sujeta el florero sobre el piano |
| Sonrisa de Victoria | 554,2–556,2 | 3:26.0–3:28.0 | Primer plano de Victoria |

**Corrección del diagnóstico de la v1.** El bloque 1 de Labs (0:12–0:18) no muestra «una figura que se levanta», sino la rama con el anillo. El bloque 4 (0:35–0:42) no muestra el anillo en la rama, sino la mano de la muerta. La v1 decía también que Víctor y Victoria «terminan tocando juntos», y eso es falso. El error vino de escribir partiendo del texto de Labs sin mirar la imagen: de ahí sale la regla 9.

## 3. Cómo está hoy el montaje de Labs (0:00–4:12)

| Bloque Labs | Montaje (comprobado) | Película | Qué se ve | Voz | Silencio al final |
|---|---|---|---|---|---|
| 0 | 0:00–0:12.0 | 545,0–557,0 (Labs comprobado) | Víctor al piano, el susto, Victoria | 0:00–~0:11.5 | — |
| 1 | 0:12.0–0:18.5 | 989,0–995,5 (Labs comprobado) | Víctor y la rama con el anillo | 0:12.0–0:17.3 | 1,2 s |
| 2 | 0:18.5–0:25.1 | 2218,4–2225,0 (Labs estimado) | Victoria sorprendida (0:20) | 0:18.5–0:23.8 | 1,3 s |
| 3 | 0:25.1–0:35.1 | 2040,0–2050,0 (Labs comprobado) | Víctor y la novia en el bosque azul (0:28) | 0:25.1–0:31.4 | 3,7 s |
| 4 | 0:35.1–0:42.1 | 1015,0–1022,0 (Labs comprobado) | La mano de la muerta agarra a Víctor | 0:35.1–0:40.4 | 1,7 s |
| 5 | 0:42.1–0:45.6 | 1036,0–1039,5 (Labs comprobado) | «Hoy te resumo…» | 0:42.1–0:44.2 | 1,4 s |
| 6 | 0:45.6–1:24.5 | 120,8–159,7 (Labs estimado) | Pueblo, **créditos de la película en pantalla** (0:48–1:12) | 0:45.6–1:12.8 | **11,7 s** |
| 7 | 1:24.5–2:04.7 | 159,7–199,9 (Labs estimado) | Los Van Dort, el carruaje | 1:24.5–1:52.0 | **12,7 s** |
| 8 | 2:04.7–2:46.8 | 216,4–258,5 (Labs estimado) | Los Everglot en su mansión | 2:04.7–2:39.2 | **7,6 s** |
| 9 | 2:46.8–3:28.8 | 515,0–557,0 (Labs comprobado) | La escena del piano | 2:46.8–3:13.7 | **15,1 s** (silencio digital total) |
| 10 | 3:28.8–4:11.8 | 586,0–629,0 (Labs estimado) | Victoria y Víctor hablan | desde 3:28.8 | (fuera de lo medido) |

**Medido:**
- **Silencio muerto:** 47,1 s en cuatro huecos.
- **Velocidad de la voz:** 152–165 palabras por minuto en el cuerpo. El acuerdo pide ≥ 170.
- **Lo que fallaba en la v1 de Labs:** promesa abstracta, «hijo de su madre» sin motivo, un conflicto de mitad de película adelantado, créditos en pantalla, el piano mudo, «sigamos» repetido y sin título en broma.

## 4. Guion v2 (lo que Jhon pasaría a Fish Audio)

La columna **Intención** dirige la voz y no se lee. El texto hablado es solo el de la columna **Texto**.

| ID | Texto | Intención | Película (imagen) | Imprescindible | Montaje propuesto (estimado) |
|---|---|---|---|---|---|
| G1 | Imagínate que mañana te casas con una chica que eligieron tus papás… y que, cuando por fin la conoces, resulta que te cae bien. | Calma, cómplice | 534,0–538,0 Víctor toca + 545,0–549,2 Victoria detrás de él (fotograma) | — | 0:00.0–0:07.8 |
| G2 | Tú, de nervioso, arruinas el ensayo, así que te vas solito al bosque a practicar los votos… y le pones el anillo a lo que parece una rama… | Narra tranquilo y deja la frase en suspenso | ≈960–972 votos (Labs estimado) + **989,2–993,5** Víctor y el anillo en la rama (fotograma) | **La rama con el anillo se ve cuando la voz dice «anillo»** | 0:08.1–0:17.2 |
| G3 | …pero esa rama era el dedo de una muerta. | Golpe seco, más lento | **1016,9–1019,0** mano con el anillo (fotograma) | **Sí.** «Muerta» cae sobre el primer plano de la mano (≈1017,9) | 0:17.7–0:20.6 |
| G4 | Y acabas de casarte con ella. | Pausa antes, seco | 2040,0–2042,0 (Labs comprobado; en el fotograma 0:28 se ven los dos) | — | 0:21.4–0:23.3 |
| G5 | Ahora tienes una novia viva que te espera arriba y una esposa muerta que no piensa soltarte. | Enumerando, sube la tensión | ≈2219–2221 Victoria (Labs estimado; fotograma 0:20) + **1019,0–1020,0** el brazo agarrado (fotograma) | «No piensa soltarte» cae sobre la mano que agarra | 0:23.7–0:29.2 |
| G6 | ¡Ayala vida, pelao! ¿Y ahora cómo sales de esa? | Arranque corto, con motivo: el lío ya se ve | **1020,0–1021,8** Víctor se cae (fotograma) + ≈2045–2046 (Labs comprobado) | — | 0:29.5–0:32.5 |
| G7 | Hoy te resumo El cadáver de la novia. | Calma, presentación | 1036,0–1039,5 (Labs comprobado; requerido 1038–1039, final) | Título | 0:32.9–0:36.4 (voz + título) |
| C1 | La historia arranca en el pueblo, con los papás de Víctor camino al ensayo de la boda. Faltan diez minutos y la señora Van Dort está que no se aguanta: todo tiene que salir perfecto, cada detalle en su sitio, nada fuera de lugar. Le da órdenes a todo el mundo. Pero fíjate en una cosa: no lo hace por amor al hijo. | Conversado, ritmo ágil | ≈150–170 (Claude estimado: después de los créditos), dentro de 120,8–199,9 de Labs | Sin créditos en pantalla | 0:36.4–0:56.8 |
| C2 | Para ella, casar a Víctor es el boleto para subir de clase. Lo dice clarito: van a estar en lo alto de la sociedad, cenando con la realeza. O sea, tienen plata, pero no tienen apellido, y lo quieren comprar con el hijo. El pelao no se casa: lo están invirtiendo. ¡Qué descaro, oye! | Indignación que va creciendo; el remate sube | ≈172–190 (Labs estimado 159,7–199,9; en los fotogramas 1:24–2:04 se ve a los Van Dort) | — | 0:57.3–1:14.8 |
| C3 | Del otro lado del pueblo, en la mansión de los Everglot, la cosa no está mejor. Lady Everglot dice que es un día horrible para una boda, que no podría ser peor. Y el marido, serio, le contesta que claro que podría: los Van Dort podrían ser nobles en la ruina, sin un centavo… como ellos dos. Ahí está la vaina: unos tienen plata sin apellido, los otros apellido sin plata, y a los novios nadie les preguntó nada. | Irónico, pausa antes de «como ellos dos» | ≈220–246 (Labs estimado 216,4–258,5; en los fotogramas 2:04–2:44 se ve a los Everglot) | Lord Everglot cuando dice «claro que podría» (por ubicar) | 1:16.8–1:42.4 |
| C4a | Mientras tanto, en esa misma mansión, Victoria se está arreglando cuando escucha un piano. Se asoma por la baranda y ve que es Víctor, que llegó temprano y está tocando solito, bajito, como para él solo. Y ella, sin hacer ruido, va bajando la escalera… | Se suaviza la voz | 515,0–520,0 espejo + 521,0–524,0 baranda + 534,0–538,0 Víctor toca + 540,0–544,5 Victoria baja (todo por fotograma) | Cada imagen con su frase: «escucha» → espejo, «se asoma» → baranda, «Víctor» → piano, «bajando» → escalera | 1:42.9–1:57.5 |
| — | *(sin voz: suena el piano de la película)* | — | **545,0–549,2** (Labs comprobado, requerido 546–549; fotograma) | **Sí** | 1:57.7–2:02.0 |
| C4b | …hasta que Víctor se da cuenta, pega tremendo brinco y casi tumba el florero. | Divertido, rápido | **549,2–553,8** salto y florero (fotograma) | «Brinco» cae sobre el salto (≈550) | 2:02.0–2:06.6 |
| C5 | Victoria le propone que se llamen por el nombre, y el pobre Víctor se queda frío: «¿Victoria?». Ella, toda tierna, le cuenta que desde niña soñaba con casarse enamorada de verdad, y después se ríe de sí misma. Y Víctor, en vez de decirle algo bonito, se enreda: que sí, que no, que cielos, que perdón. ¡Víctor, la muchacha te está abriendo el corazón y tú pidiendo disculpas! | Divertido; el reclamo final con fuerza | 554,2–556,2 sonrisa de Victoria (fotograma) + 586,0–629,0 (Labs estimado, srt-100 a srt-114) | Cara de Víctor cuando dice «¿Victoria?» | 2:07.0–2:29.0 |
| C6 | En pleno ensayo se aparece un tipo que nadie conoce: Lord Barkis. Dice que es malo para las fechas y que por eso llegó antes. Lady Everglot pregunta si es pariente, el marido ni se acuerda… y aun así le traen una silla. Gente confiada. Tú quédate con esa cara. | Desconfiado, más lento al final | 719,5–746,0 (Labs estimado, srt-141 a srt-146) | La cara de Barkis con «esa cara» | 2:30.5–2:46.7 |

**Total:** 474 palabras en ~2:47, a 185 palabras por minuto. **Silencios previstos:** solo el piano (4,3 s, con sonido de la película) y los gestos del mapache (con ambiente debajo).
**Gancho:** ahora termina en las dos novias. No adelanta cómo resuelve Víctor el lío ni presenta a Barkis.
**Panameñismos** («ayala vida», «pelao», «la vaina», «oye», «tremendo brinco»): pocos y con motivo. Jhon decide si suenan naturales.

## 5. Propuestas con segundos y motivo

| ID | Tipo | Cuándo (montaje estimado) | Película | Motivo | Base |
|---|---|---|---|---|---|
| S1 | Sonido original | 1:57.7–2:02.0, sin voz | 545,0–549,2 | La música de la escena dice que Víctor toca para él solo. Termina justo antes del susto, y así el corte cae sobre el salto. | Labs lo marcó imprescindible. 4,3 s, por debajo de 10 s. Hay que escucharlo en la película. |
| S2 | Decisión de Jhon | — | — | Labs ya usa audio original en 2 bloques (película 1039,5–1044,5 y 4100,8–4106,1). Con S1 serían 3, y la regla dice 1 o 2. Codex propone dejar el piano en el piloto y comparar los tres cuando se edite la película entera. Estoy de acuerdo. Para el video completo, Jhon elige: (a) el piano reemplaza uno de los de Labs; (b) el piano va de fondo bajo la voz; (c) se aceptan 3 por ser un musical. | Regla del 04-12-2026 |
| S3 | Mismo plano dos veces | 0:00 y 1:58 | 545–549 | El piano aparece en el gancho y en el cuerpo. Suena solo en el cuerpo. | Regla de mapa de sonido |
| R1 | Aguantar reacción | Dentro de C5, ~2:10 | ≈590–596 (Claude estimado) | Víctor congelado con «¿Victoria?»: 1,5–2 s sobre su cara. | «Deja respirar las reacciones que cuentan algo» |
| R2 | Aguantar reacción | Dentro de C3, ~1:31 | Por ubicar entre 216 y 258 | La cara seria de Lord Everglot con «claro que podría». | Fotogramas 2:04–2:28 del montaje |
| M1 | Mapache | Entra en «descaro» (~1:13.9) y sigue hasta 1:16.8 | Ambiente de la imagen de C2 debajo | Indignado: la rabia tiene motivo, unos padres que usan al hijo. | Máximo 3 por minuto; nunca en el gancho |
| M2 | Mapache | Entra en «disculpas» (~2:28.2) y sigue hasta 2:30.5 | Ambiente de la imagen de C5 debajo | Mano a la cara: remata la torpeza de Víctor. | Ídem |
| T1 | Título y título en broma | 0:32.9–0:36.4 | Sobre 1036,0–1039,5 | «EL CADÁVER DE LA NOVIA»; 1 s después, en broma: «o cómo comprometerte por accidente con una muerta». Salen juntos. | Acuerdo: entre 30 y 50 s |
| T2 | Rótulos | «Victoria» ~1:43 (515 s); «Víctor» ~1:48 (534 s); «Lord Barkis» con su primera mención en C6 | — | Cada rótulo aparece con la primera mención en la que el personaje está en pantalla. | Pruebas del PR #13 (±1,2 s) |
| T3 | Tarjeta de lugar | Inicio de C3, ~1:17 | — | «MANSIÓN EVERGLOT»: la historia cambia de casa. | Tarjeta al cambiar de sitio |
| X1 | Censura | — | — | Sin palabras para censurar. | — |

## 6. Lo que sigue pendiente (para Codex o con la película)

1. **Sonido del piano (545,0–549,2):** escucharlo en la película. Comprobar que no tenga voces y que el corte a 549,2 no corte una nota a la mitad.
2. **Créditos:** dónde terminan (≈121–150 s, estimado). C1 debe usar imagen sin texto.
3. **Votos en el bosque (≈960–972):** ubicar un plano de Víctor ensayando, para la primera mitad de G2.
4. **R1 y R2:** el segundo exacto de la cara de Víctor («¿Victoria?») y de la de Lord Everglot.
5. **Victoria sorprendida en G5:** el fotograma 0:20 del montaje da ≈2219,9. Confirmar los bordes.
6. **Ambiente bajo el mapache:** sacarlo del sonido de la película en la imagen de C2 y de C5.

## 7. Reglas candidatas (sirven para cualquier película)

Cada una se probó en **1 película** (esta). Se confirman o se retiran según el acuerdo.

1. **Gancho:** «tú» o protagonista, la situación, un giro con «pero» y un dilema sin desenlace, antes del título (30–50 s). La frase del giro cae sobre la imagen que lo prueba.
2. **El gancho se centra en un solo conflicto.** Los personajes que todavía no influyen se presentan en el cuerpo.
3. **Sin arranques de rabia en el gancho** salvo que la imagen ya muestre el motivo.
4. **Recortar cada imagen al largo de su voz.** Antes de recortar un hueco, mirar si la imagen tapa un momento: si lo tapa, ese hueco se vuelve sonido original o reacción. Nunca silencio.
5. **Escena guiada por la música:** la música va en una pausa propia y sin voz, y se corta justo antes del siguiente golpe de imagen.
6. **Plano repetido** entre el gancho y el cuerpo: suena solo en el cuerpo.
7. **Nada de créditos ni texto de la película en pantalla.**
8. **Rótulo:** con la primera mención en la que el personaje está en pantalla, no con la primera vez que se le nombra.
9. **Mirar antes de escribir.** Cada frase que describe una escena se escribe con sus fotogramas a la vista. El texto de Labs sirve para orientarse, no para describir la imagen. En la v1 esta falta produjo tres errores.
10. **Mapache:** entra sobre la última palabra de un remate con motivo y su gesto sigue 1,5–2 s, con ambiente debajo. Nunca en el gancho y como mucho 3 veces por minuto.
11. **Retornos variados:** el mismo «sigamos» no se repite en 3 minutos.
