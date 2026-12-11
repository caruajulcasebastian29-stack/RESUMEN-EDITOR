# Contrato: voz final (Fish Audio) → montaje

Acuerda cómo se pasan los tiempos de la voz final entre el análisis del audio (Claude,
`resumen_editor/cerebro/voz_final.py`) y el montaje (Codex).

## Flujo

1. El usuario aprueba la primera edición, que se guarda tal cual.
2. **Copiar para Fish Audio**: la app copia el texto de cada frase (`hablado`, sin marcas), en el orden del
   guion y con un salto de línea entre frases.
3. El usuario genera la voz en Fish Audio y la descarga en un solo WAV (también vale MP3).
4. **Importar voz final**: la app guarda el archivo como `voz.wav` en la carpeta de la segunda edición y llama a:

```python
from resumen_editor.cerebro import modelos, voz_final
rec = voz_final.reconocedor(modelos.ruta("whisper"))
frases = [{"id": f.id, "hablado": f.hablado,
           "ancla": f.ancla, "dur_provisional": dur_de(proyecto / "voz" / f"{f.id:03d}.wav") if f.ancla else None}
          for f in frases_del_guion]
r = voz_final.alinear(edicion / "voz.wav", frases, rec=rec, aviso=aviso)
voz_final.guardar(r, edicion / "voz_final.json")
voz_final.cortar(edicion / "voz.wav", r, edicion / "voz")   # 001.wav, 002.wav…
```

   `edicion` es la carpeta propia de la segunda edición (en el PR #8, `fish/<id>/`). **La voz provisional
   (`proyecto/voz/`) y su MP4 no se tocan nunca**; `cortar` escribe cada archivo aparte y lo mueve al final.
5. `cortar` escribe un WAV por frase con el mismo nombre que usa el motor de voz (`{id:03d}.wav`), así el
   montaje lee la voz final igual que la provisional.
6. Las frases con estado `falta` no se pueden montar. Las de estado `revisar` se montan con sus tiempos y
   su lote queda pendiente, con los avisos a la vista.

## `voz_final.json`

```json
{
  "version": 2,
  "wav": "voz.wav",
  "sha256": "huella del WAV que se alineó",
  "duracion": 312.48,
  "tiempos_palabra": "estimados",
  "frases": [
    {
      "id": 7,
      "inicio": 21.2,
      "fin": 24.4,
      "corte_antes": 21.0,
      "corte_despues": 24.6,
      "pausa_despues": 0.4,
      "cobertura": 0.95,
      "estado": "ok",
      "avisos": [],
      "oido": "al dia siguiente tessa llega tarde a su primera clase",
      "palabras": [{"p": "al", "inicio": 21.2, "fin": 21.31}, "…"],
      "ancla_sugerida": null
    }
  ],
  "sobrantes": [
    {"inicio": 16.12, "fin": 19.98, "texto": "pero poco a poco…", "aviso": "Repite la frase 6.", "repite": 6}
  ],
  "resumen": {"ok": 6, "revisar": 1, "falta": 1}
}
```

| Campo | Qué es |
|---|---|
| `id` | El mismo `id` de la frase en `guion.json`. Es la llave entre los dos lados. |
| `inicio`, `fin` | Segundos del WAV donde empieza y termina la voz de la frase (sin la pausa). |
| `corte_antes`, `corte_despues` | Dónde cortar el WAV para esa frase: en medio de la pausa que la rodea. Nunca pisan la frase vecina ni un trozo sobrante. |
| `pausa_despues` | Silencio real entre esta frase y la siguiente (`null` en la última). Sirve para decidir la transición. |
| `cobertura` | Parte de las palabras del guion que se oyeron (0 a 1). |
| `estado` | `ok` · `revisar` · `falta` (no se oye: `inicio`, `fin` y cortes en `null`). Va a `revisar` si se oye incompleta (menos del 80 %), si cambia una palabra que no es nombre propio («salta» por «salva»), si se pierde o se añade una palabra decisiva («no», «nunca», «nadie», cifras…), si se repite, si no hay ninguna pausa con la siguiente o si tiene un momento imprescindible. |
| `avisos` | Frases en español para mostrar al usuario tal cual. |
| `oido` | Lo que Whisper entendió en ese tramo, sin tildes ni signos. Para mostrar al revisar. |
| `palabras` | Cada palabra oída con su tiempo. **Es una estimación** (`tiempos_palabra: "estimados"`): el tramo se reparte según el largo de las palabras. Sirve para mostrar y ubicar más o menos, no para fijar una acción. |
| `ancla_sugerida` | Solo en frases con momento imprescindible: el instante proporcional al de la voz provisional. Es una sugerencia para que el usuario lo confirme escuchando; no es una medición. |
| `sobrantes` | Voz que no corresponde a ninguna frase: repeticiones de una frase entera (`repite` = id, también si es de 1 a 3 palabras) o texto de más (desde 3 palabras). Si el guion escribe la misma frase dos veces, no es repetición. |
| `sha256` | `cortar` se niega a usar tiempos viejos si el WAV cambió. |

Todos los tiempos van en segundos, con 3 decimales, desde el comienzo del WAV.

## Cómo se calculan los tiempos

1. Se buscan los silencios (más de 30 dB bajo el habla fuerte): desde 0,12 s para partir la transcripción
   y desde 0,05 s para el borde entre dos frases.
2. Cada tramo de voz entre silencios se transcribe con el Whisper de la app. Los tramos de menos de 1 s se
   juntan con el siguiente.
3. Las palabras oídas se emparejan con las del guion en orden. Solo los nombres propios (mayúscula que no
   abre oración) aceptan una escritura parecida («Harding» por «Hardin»).
4. El borde de cada frase se lleva al silencio más cercano (hasta 0,8 s), así el corte no se come sílabas.

## Lo que todavía no mide

El instante de una palabra dentro de la frase. Medirlo de verdad necesita un alineador forzado (un modelo
que dé el tiempo de cada sonido); con un reparto por sílabas probé y el error llegó a 0,4 s, peor que el
reparto por letras en voz rápida. Por eso el momento imprescindible se confirma escuchando.

## Prueba con voz real (Kokoro, mismo guion de 8 frases, versión 2)

| Grabación | Resultado | Error de los bordes |
|---|---|---|
| Ritmo normal, pausas 0,25–0,6 s | 8 ok | ≤ 0,07 s |
| Ritmo rápido (1,3×), pausas 0,1–0,3 s | 8 ok (la pausa de 0,1 s ahora se usa) | ≤ 0,02 s |
| Falta la frase 4 y la 6 se repite | 4 = falta, 6 = revisar, repetición en `sobrantes` | ≤ 0,07 s |

Tarda unos 13 s por cada 25 s de voz en un procesador de 2 núcleos; casi todo es Whisper.
