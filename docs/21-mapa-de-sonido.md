# Partida de sonido y ritmo

La propuesta automática se guarda en `entender/sonido-propuesto.json`. Codex
usa el mismo formato para importaciones y cambios del usuario. Claude puede
trabajar y probar el análisis en su propia rama.

```json
{
  "version": 1,
  "huella": "sha256 que devuelve el estado de Sonido para este proyecto",
  "eventos": [
    {"id": "puerta", "pista": "original", "inicio": 120.4, "fin": 122.0,
     "motivo": "El golpe de la puerta revela quién llegó.", "estado": "por_confirmar"}
  ]
}
```

Los tiempos corresponden al archivo completo de película antes del montaje.
En un paquete de Labs corresponden a `pelicula` en los clips de su mapa.
La huella corresponde al video de origen en proyectos directos y al mapa
normalizado de Labs para paquetes. Se puede copiar desde el panel.

- Los valores de `pista` son `original`, `ambiente`, `musica` o `pausa`.
- Los valores de `estado` son `por_confirmar`, `usar` u `omitir`. El
  analizador propone con `por_confirmar` y escribe un motivo verificable.
- Una propuesta debe cubrir un tramo preciso. Si el montaje actual ya no
  contiene el tramo, se indica en la revisión, sin moverlo a otra escena.
- `pausa` recorta la música y el ambiente en esa escena. Conserva la voz y
  el sonido original que se haya elegido.
- Cada pista de fondo puede usar un archivo local. `desde` es el segundo
  inicial opcional para usar ese archivo en un evento de ambiente o música.
- Para reutilizar audio original en un proyecto de Labs, se selecciona la
  pista de la misma copia de la película. El MP4 del resumen puede traer
  narración anterior y queda fuera de esa pista de sonido original.

Pruebas cortas de diálogo con remate, acción muda y escena donde importa el
audio original. El mapa de película se vuelve a ubicar al cambiar la voz.
Las películas completas se comprueban en la última partida.
