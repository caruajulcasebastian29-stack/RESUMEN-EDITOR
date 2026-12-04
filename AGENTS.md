# Instrucciones para agentes (Codex y otros)

Antes de nada, lee **[docs/12-para-codex.md](docs/12-para-codex.md)**: ahí están las ideas del
proyecto, lo que la app ya tiene, lo que le falta y el encargo actual.

## Encargo actual

Analizar la app y escribir recomendaciones en `docs/13-recomendaciones-codex.md`. **No cambies el
código hasta que Jhon apruebe**.

## Reglas del proyecto

- Todo gratis. Nada de servicios de pago.
- Jhon no es programador: nunca le pidas abrir CMD ni pegar comandos. Recibe un instalador.
- Su equipo tiene una RTX 3050 de 4 GB: solo cabe un modelo de IA a la vez (`resumen_editor/turno.py`).
- Escribe en español sencillo: la interfaz, los mensajes y los comentarios.
- Cada proceso largo necesita pausar/reanudar, reintentar y cancelar.
- No modifiques `instalador/requirements-windows.txt`: obliga a reinstalar todo. Las librerías
  nuevas entran por `resumen_editor/complementos.txt`.
- Los cambios se prueban en el banco (`pruebas/banco/`, se dispara con `pruebas/pedido.txt`).
  La versión se publica cambiando `instalador/version.txt`.
- No guardes claves en el código.
