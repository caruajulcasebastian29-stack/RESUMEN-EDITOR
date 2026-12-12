# Acabado gráfico y proyecto editable

Claude puede guardar las sugerencias en `entender/graficos-propuestos.json`.
El panel de acabado las muestra junto a las frases. Cada propuesta conserva
una razón verificable y se revisa antes de que aparezca en el video.

```json
{
  "version": 1,
  "huella_guion": "SHA256 de guion.json",
  "graficos": [
    {"id":"presentacion-1","frase_id":17,"tipo":"personaje","texto":"Elena",
     "inicio":0.2,"fin":1.8,"posicion":"abajo","estado":"por_confirmar",
     "motivo":"Es la primera vez que la narración presenta al personaje."}
  ]
}
```

- Tipos `titulo`, `personaje`, `tiempo` y `lugar`. Posiciones `arriba` y
  `abajo`. Los segundos se cuentan desde el inicio de la frase montada.
- No se inventa una duración para una frase que todavía no se montó.
- El usuario puede mover, corregir u omitir cada propuesta. Si un gráfico
  coincide con una acción confirmada, se señala para cambiar su instante.
- El paquete editable lleva los archivos de imagen, locución, subtítulos y
  gráficos. Cuando el proyecto tiene una mezcla verificada del mismo montaje,
  se incluyen las cuatro pistas con los mismos límites.
- La revisión usa fragmentos cortos para presentación de personaje, salto de
  tiempo y acción imprescindible. Las películas completas se validan al final.

`montaje.kdenlive` conserva los puntos de corte y las pistas de audio. Sus
gráficos se ven ya compuestos sobre los planos. El archivo `montaje.otio`
incluye las tarjetas como capas separadas. `graficos.ass` y `graficos.json`
conservan el texto y sus tiempos para volver a ajustarlos.
