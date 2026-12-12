# Ajuste visual por frase

Claude propone tomas en `entender/cortes-propuestos.json`. El usuario las puede
escuchar y ver antes de aplicar. La selección automática de una propuesta no
modifica el montaje.

```json
{
  "version": 1,
  "huella_guion": "SHA256 de guion.json",
  "propuestas": [
    {"id": "puerta", "frase_id": 17, "inicio": 12.4, "fin": 16.9,
     "motivo": "Se ve la mano abrir la puerta antes de la reacción."}
  ]
}
```

Los segundos corresponden al archivo que monta Resumen Editor. En un paquete
de Labs corresponden a `inicio` y `fin` del recorte importado. Se necesitan
segundos verificados en la imagen. Un tramo sugerido siempre lleva un motivo y
puede ser más largo que la voz, de modo que el montador tenga margen para
ajustar la entrada y salida. Si hay una acción imprescindible confirmada, la
toma debe contenerla en su instante de voz.

La pausa con audio original requiere que el sonido y su imagen provengan del
mismo tramo. La pista limpia del proyecto se usa cuando se puede verificar su
correspondencia. La prueba corta cubre acción, reacción y suspenso antes de la
validación con películas completas.

El modo de vista retiene la versión completa anterior. Al aplicar, se vuelve a
renderizar la frase seleccionada, se recompone el MP4 y se revisan los lotes
cuya imagen o empalme cambió. La vista no se puede aplicar sobre otro guion,
otra grabación o otro montaje.

Para dejar oír un sonido después de la frase, se añade su tramo de imagen y
audio limpio juntos. Se valida la acción imprescindible antes de renderizar.
Si aparece un mapache encima de esa acción, se deja libre la imagen en esa
frase. El paquete de Labs mantiene disponible el ajuste de imagen. La pausa
con sonido original requiere una pista limpia sincronizada con su recorte.

Una toma corta puede proteger una acción dentro de una frase larga. Se conserva
el intervalo confirmado en el instante de voz y se completa lo anterior y lo
posterior con tomas de la evidencia, en el orden de la escena. La vista manual
también usa este criterio cuando hay una acción confirmada. Si falta material
de un lado, se pide revisar la frase antes de volver a montar.
