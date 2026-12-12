# Contrato: mapa de sonido → mezcla

Acuerda cómo pasa Claude (`resumen_editor/cerebro/mapa_sonido.py`) sus decisiones de sonido a la mezcla de
Codex. El mapa propone; la mezcla aplica y deja escuchar y corregir cada decisión antes de exportar.

## Cómo se llama

```python
from resumen_editor.cerebro import mapa_sonido
mapa = mapa_sonido.para_proyecto(proyecto.dir, aviso)   # escribe proyecto/mapa_sonido.json
```

Usa lo que ya dejó el análisis en `entender/`: `palabras.json`, `mapa.json`, `tomas.json` y `musica.wav`
(la película sin narración). También usa `fondo.wav` y `guion.json`. El análisis del proyecto no escucha los
sonidos, así que si falta `entender/sonidos.json` lo hace aquí (modelo CED, el mismo de las referencias).
Con el paquete de Labs (video mudo, sin `fondo.wav`) el mapa sale igual, con evidencia más débil y avisos.

Todos los tiempos van en **segundos del video de origen**, los mismos de `fuente` en el guion.

Además escribe `entender/sonido-propuesto.json`, en el formato que importa la mezcla de Codex
(`docs/21-mapa-de-sonido.md`, PR #9), con la huella que pide `mezcla.fuente()`:

| Del mapa | A la mezcla |
|---|---|
| cada `momento` | `pista: "original"`, `estado: "por_confirmar"`; si tiene evidencia insuficiente, `"omitir"` (se escucha y se activa a mano si sirve) |
| escena `musica_original` / `musica_nueva` / `ambiente` | `pista: "original"` / `"musica"` / `"ambiente"` sobre todo el hecho |
| escena con `pausa_antes_del_golpe` | `pista: "pausa"` en el segundo anterior al golpe |
| paquete de Labs | los segundos pasan al tiempo de la película con los `clips` (`pelicula`); un tramo no cruza a otro clip |

Probado contra `mezcla.validar` de la rama `codex/mezcla-sonido`: la propuesta del video 4.4 pasa (29 eventos).

## `mapa_sonido.json`

```json
{
  "version": 1,
  "duracion": 678.3,
  "fondo_medido": true,
  "momentos": [
    {"n": 21, "tipo": "dejar_sonar", "que": "disparo_o_explosion", "inicio": 593.35, "fin": 596.0,
     "motivo": "Se oye un disparo o una explosión en la película: marca el golpe de la acción.",
     "evidencia": {"modelo": 0.52, "sube_db": 14.2, "en_corte": true, "fuente": "fondo.wav"},
     "confianza": "alta", "evidencia_insuficiente": false},
    {"n": 25, "tipo": "dejar_sonar", "que": "dialogo", "inicio": 675.97, "fin": 678.25,
     "texto": "Ja ja ja el pendejo", "voz_de_pelicula": true, "confianza": "baja",
     "evidencia_insuficiente": true,
     "aviso": "Tiene una grosería: escucharla antes de dejarla en un video de YouTube."}
  ],
  "musica_original": [{"inicio": 231.0, "fin": 235.0, "animo": "graciosa"}],
  "escenas": [
    {"inicio": 0.0, "fin": 30.0, "emocion": "tension", "fondo": "ambiente", "animo": null,
     "pausa_antes_del_golpe": true, "momentos": [3], "evidencia_insuficiente": false,
     "motivo": "Escena de suspenso casi sin música en la película: mejor su ambiente bajo la voz y una pausa de 0,8 a 1,2 s antes del golpe."}
  ],
  "frases": [
    {"id": 12, "fondo": "musica_nueva", "animo": "graciosa",
     "dejar_sonar": {"n": 10, "inicio": 134.89, "fin": 135.91, "que": "dialogo", "colocar": "despues_de_la_voz"},
     "pausa_despues_s": 1.22, "descartados": [], "evidencia_insuficiente": false,
     "motivo": "Un personaje dice «¡PETA!»: … Va en una pausa propia después de la voz, para no tapar la frase."}
  ],
  "avisos": ["No hay mapa de la historia: las escenas se toman de 30 en 30 s y sin emoción."]
}
```

| Campo | Qué es |
|---|---|
| `momentos` | Sonidos de la película que pueden aportar: `grito`, `disparo_o_explosion`, `golpe`, `vidrio`, `llanto`, `risa`, `sirena_o_alarma`, `aplausos_o_publico`, `dialogo` (línea corta de un personaje, hasta 12 palabras y 4 s) y secundarios (`suspiro_o_queja`, `efecto_comico`, `animal`, `auto`, `pasos_puerta`, con confianza baja salvo evidencia muy fuerte). `inicio` es el instante del golpe: con `fondo.wav` se mide cada 50 ms; sin él, al segundo. Se deja sonar hasta 3 s. |
| `confianza` | `alta`: el modelo lo oye (≥ 0,4) **y** el volumen sube ≥ 6 dB. `media`: una de las dos cosas, o una línea de diálogo. `baja`: evidencia insuficiente. |
| `evidencia_insuficiente` | `true` → la mezcla no lo aplica sola; se ofrece para escuchar. También queda así un diálogo con groserías, porque los videos van a YouTube. |
| `voz_de_pelicula` | El sonido está en la pista de voces de la separación (`entender/voz.wav`), no en `fondo.wav`. |
| `musica_original` | Tramos de 4 s o más donde la película ya tiene música con un ánimo claro. |
| `escenas[].fondo` | `musica_original` (la de la película: su ánimo encaja con la escena) · `musica_nueva` (con `animo`) · `ambiente` (suspenso sin música: el ambiente de la película bajo la voz y `pausa_antes_del_golpe`). Sin mapa de la historia, `evidencia_insuficiente: true`. |
| `frases[]` | Una por frase del guion, si existe. `dejar_sonar`: el sonido elegido para esa frase (como mucho uno), colocado **después de la voz**; `pausa_despues_s` es la pausa que la mezcla abre para que se oiga sin tapar la narración. Si el guion marca pausa y no hay sonido: 1 s para que la escena respire. |
| `descartados` | Sonidos de la frase que no se usan y por qué: evidencia insuficiente, o **gancho que adelantaría una revelación** (en frases con varias `fuentes`, nada del último cuarto ni de un hecho con importancia 5). |

## Lo que revisa cada uno

- **Codex** comprueba en la vista previa que cada marca cae en el momento correcto y que ninguna tapa una
  frase ni adelanta una revelación.
- **Claude** escucha la mezcla y busca palabras tapadas, cambios bruscos de volumen y pausas accidentales.

## Límites que conviene saber

- Las etiquetas vienen de un modelo que escucha ventanas de 2 s; sin `fondo.wav` el instante se conoce al
  segundo.
- La línea de un personaje depende de la separación de hablantes, que a veces confunde al narrador con un
  personaje: por eso va siempre con confianza `media` o menos.
- La emoción de cada escena sale del mapa de la historia; si falta, la música queda sin ánimo propuesto.

## Cambios tras la revisión de Codex (PR #10)

- **Cada sonido se mide en su pista.** Gritos, risas, llanto y quejas se miden en `entender/voz.wav`, porque
  `sonidos.analizar` los toma de ahí. El resto se mide en `fondo.wav` (o `entender/musica.wav`). Cada momento
  lleva `pista: "voz" | "fondo"`, y en la propuesta va como `pista_pelicula`. Si falta la pista de voces,
  esos sonidos quedan con evidencia insuficiente y no se les atribuye un pico del fondo.
- **El gancho lo decide la marca del guionista.** `gancho: true` del `guion.json` cuenta aunque la frase tenga
  una sola fuente.
- **Lo no escuchado no es silencio.** Cada escena guarda `cobertura`, la parte del tramo que el análisis escuchó
  de verdad. Por debajo de 0,5 no se propone ambiente ni pausa, y la escena queda con evidencia insuficiente.
  El porcentaje de música se calcula sobre lo escuchado.
- **«Detener» no guarda nada.** La cancelación del proyecto se propaga. `mapa_sonido.json` y
  `sonido-propuesto.json` quedan como estaban.
- **Empalmes de Labs.** Un sonido que cruza un empalme se divide en un tramo por clip, con ids `…-1`, `…-2`.
  Los clips congelados se saltan.
- **Remate después de la voz.** Si el sonido fue elegido para una frase, el evento lleva `frase: <id>` y
  `colocar: "despues_de_la_voz"`. `mezcla.validar` descarta esos campos sin error. Para usarlos, la mezcla
  tiene que abrir la pausa al montar la voz de esa frase, no sobre un video ya cortado.
- **El narrador encima.** En un proyecto, `voz.wav` trae también al narrador. Si el narrador habla en el tramo
  de un grito, una risa o un llanto, no se mide el pico, porque podría ser una sílaba suya. El momento queda
  para escucharlo antes de usarlo.
