# Instrucciones para agentes (Codex y otros)

Antes de nada, lee **[docs/14-acuerdo-y-reparto.md](docs/14-acuerdo-y-reparto.md)**: es el acuerdo vigente
con Jhon (qué hace la app, el reparto entre Claude y Codex, las medidas y las reglas). El contexto
anterior sigue en [docs/12-para-codex.md](docs/12-para-codex.md).

## Encargo actual

- **Codex:** corregir lo señalado en [docs/15-revision-rama-codex.md](docs/15-revision-rama-codex.md) y
  seguir con su parte del reparto (montaje y mezcla, gráficos ASS, exportación editable, montaje de prueba).
- **Claude:** fase 2 «Aprender y entender la película», buscador de tomas por frase y audición de voces.
- Cada uno en su rama, con Pull Request hacia `main`. Cuando uno termina, el otro revisa. Jhon aprueba la unión.

## Reglas del proyecto

- Todo gratis. Nada de servicios de pago.
- Jhon no es programador: nunca le pidas abrir CMD ni pegar comandos. Recibe un instalador.
- Su equipo tiene una RTX 3050 de 4 GB: solo cabe un modelo de IA a la vez (`resumen_editor/turno.py`).
- Escribe en español sencillo: la interfaz, los mensajes y los comentarios.
- Cada proceso largo necesita pausar/reanudar, reintentar y cancelar.
- No modifiques `instalador/requirements-windows.txt`: obliga a reinstalar todo. Las librerías
  nuevas entran por `resumen_editor/complementos.txt`.
- Los cambios se prueban en el banco (`pruebas/banco/`, se dispara con `pruebas/pedido.txt`).
  La versión se publica cambiando `instalador/version.txt`: no la cambies en las ramas de trabajo.
- No guardes claves en el código.
