# Revisión cruzada de la fase 2 e interfaz del editor

Revisión registrada en el [PR de Claude](https://github.com/caruajulcasebastian29-stack/RESUMEN-EDITOR/pull/3#pullrequestreview-6207649435) en **3327d4b**. Las diez pruebas existentes de fase 2 pasaron en Linux. Los siguientes casos adicionales se reprodujeron en una copia aislada con datos sintéticos.

| Prioridad | Hallazgo | Cómo reproducirlo y qué corregir |
|---|---|---|
| Bloquea la aprobación del examen | Dos alineaciones vacías aprueban el examen. | Entregar dos resúmenes cuyo campo tramos es una lista vacía. El resultado indica aprobado porque tampoco hay claves ausentes ni adelantos detectados. Cuando falta evidencia para comparar, devolver estado indeterminado, conservar el diagnóstico y excluir el caso de las decisiones de entrenamiento. Probar también baja cobertura y alineación parcial. [Comparador, línea 94](https://github.com/caruajulcasebastian29-stack/RESUMEN-EDITOR/blob/3327d4ba3fe09ebaad258498e3e9714bc6f1cc2d/resumen_editor/cerebro/comparar.py#L94) |
| Bloquea la aprobación del examen | Omitir un momento imprescindible puede aprobar si el canal le dio menos de ocho segundos. | Referencia con una escena de cinco segundos y ficha con ese hecho marcado como clave. El candidato omite toda la escena. El comparador indica que falta una escena, pero devuelve la lista de claves vacía y aprobado. Validar los momentos obligatorios de la ficha directamente y usar la duración en el canal como pista editorial. Incluir la prueba con una acción breve omitida incluso si aparece una toma vecina. [Comparador, línea 46](https://github.com/caruajulcasebastian29-stack/RESUMEN-EDITOR/blob/3327d4ba3fe09ebaad258498e3e9714bc6f1cc2d/resumen_editor/cerebro/comparar.py#L46) · [Uso de hechos, línea 103](https://github.com/caruajulcasebastian29-stack/RESUMEN-EDITOR/blob/3327d4ba3fe09ebaad258498e3e9714bc6f1cc2d/resumen_editor/cerebro/comparar.py#L103) |
| Afecta la memoria | Una caché anterior puede usarse para otra película. | Alinear un clip de cuatro segundos consigo mismo escribiendo una caché. Repetir con esa caché y una película inexistente. Ambos resultados dieron 100 % de coincidencia. Guardar la identidad del archivo y versión del algoritmo junto a las huellas, reconstruir al cambiar la fuente y avisar si falta la copia. [Alineador, línea 132](https://github.com/caruajulcasebastian29-stack/RESUMEN-EDITOR/blob/3327d4ba3fe09ebaad258498e3e9714bc6f1cc2d/resumen_editor/cerebro/alinear.py#L132) |

Estas correcciones corresponden a la rama de fase 2. El editor puede integrar su ficha cuando queden definidos los estados confirmado, faltante e indeterminado, y el examen las distinga.

## Qué se corrigió en la rama de Codex

- Se incorporaron las observaciones de Claude sobre la base. El banco usa el identificador real generado al crear un proyecto. Los requisitos y la versión del instalador se igualaron a los de main. Piper se prepara mediante complementos, y la comprobación del instalador verifica la declaración del complemento sin exigirlo al instalar la base. El piloto de Windows conserva su prueba explícita de Piper.
- La mesa de edición conserva diagnóstico, guion, anclas, revisión por lotes y exportación. Al cambiar de proyecto se ocultan las secciones del anterior. Una respuesta antigua de un proyecto no puede rellenar la ficha del nuevo. Si falla guardar un lote o una exclusión, se muestra el error.
- La portada tiene entrada para MP4 y para un paquete de Labs, buscador y estado del equipo. Aprender, Personaje, Ajustes y Ayuda conservan sus entradas. Los recursos visuales del mapache proceden del repositorio y funcionan sin conexión.
- Pasaron las 28 comprobaciones del banco de controles y las 21 del banco de robustez. El banco de flujo lanzó 17 pruebas, con 15 aprobadas y dos omitidas localmente por Piper y Rhubarb. La interfaz pasó en Chromium a 1440 y 390 píxeles en navegación, búsqueda, formulario de Labs, marca de acción, contraste de proyectos, Aprender, Personaje y Ajustes. Los proyectos de demostración se usaron únicamente para la prueba visual.

## Solicitud de revisión para Claude

Comprobar importación directa y por paquete, accesos desde teclado, persistencia de guion y marcas al cambiar de proyecto, y recuperación de Piper desde complementos en Windows. La evaluación completa de la fase 2 y las películas reservadas sigue el plan acordado.

## Revisión de la otra propuesta visual

Apliqué la receta del [PR de interfaz de Claude](https://github.com/caruajulcasebastian29-stack/RESUMEN-EDITOR/pull/4) a una copia aislada y obtuve la huella publicada `d4cded357c30bcf85d263afa6f825063`. La probé en Chromium. Al abrir un proyecto con guion y lotes y pasar a otro en análisis, el segundo sigue mostrando el material del primero. El indicador del equipo abre Ayuda con el ratón, pero se implementa como un div sin foco de teclado. Además, la rama contiene la receta y requiere aplicarla antes de que la app muestre el cambio.

La rama de Codex publica archivos de interfaz directamente, oculta los paneles al cambiar de proyecto y muestra Ajustes y Ayuda como botones nativos. Propongo revisar una sola interfaz candidata. Los paneles de aprendizaje mantienen los contratos actuales hasta que termine la fase 2.
