# 14 · Acuerdo de trabajo y reparto entre Claude y Codex

Acordado con Jhon el 05-12-2026. Este documento manda sobre los informes anteriores cuando haya diferencias.

## 1. Qué es Resumen Editor

Resumen Labs (App 1) entiende la película y entrega los cortes. Resumen Editor (App 2) hace la edición
final: rehace el guion, ajusta los cortes, mezcla el sonido, dirige al mapache y entrega un video al nivel
de los canales de referencia (FERDAN, Así Pasó, En Minutos).

**La app es para cualquier película.** Nada del código puede depender de una película concreta.
*El cadáver de la novia* es solo un caso de práctica (tipo musical). Las reglas se escriben por tipo de
escena (acción con objeto, diálogo con reacción, susto, salto de tiempo, canción…), no por película.

## 2. Las cinco fases de cada película dentro de la app

1. **Importar** el trabajo de Resumen Labs (cortes, diálogos y tiempos) y vincular la película original si
   hace falta recuperar un plano o un sonido.
2. **Aprender y entender la película.** Ficha con personajes, lugares, hechos, giros, saltos de tiempo,
   música y escenas sin diálogo. Cada dato queda ligado al segundo que lo prueba. La app aprende de los
   videos de referencia, del resumen de un canal de la misma película cuando lo haya, y de los ✓/✗ de Jhon.
3. **Proponer la mejora:** guion nuevo del mapache, imagen de cada frase, dónde cortar, dónde dejar
   respirar, dónde entran la música, el audio original y el mapache.
4. **Montar y revisar por lotes.** Imagen y voz alineadas, pistas separadas, rehacer un lote revisando los
   empalmes con el anterior y el siguiente.
5. **Terminar y exportar:** voz final, boca del mapache, mezcla, MP4 + WAV + subtítulos + proyecto editable
   (OpenTimelineIO para Kdenlive). Clipchamp queda solo para retoque manual del MP4.

## 3. Autocorrección de la memoria (fase 2)

- **Nivel película:** si la app se equivoca (por ejemplo, atribuye una acción al personaje equivocado) y
  luego encuentra la prueba que lo aclara, corrige la ficha de esa película y guarda la versión anterior y
  la evidencia.
- **Nivel regla general:** una regla de edición nueva se prueba en otras películas antes de aplicarse.
  Cada regla lleva cuántas películas la confirman y en cuáles falló; si falla seguido, se retira.
- **Prueba a ciegas:** con cada película de práctica la app hace su propio resumen sin mirar el del canal,
  lo compara con el del canal y con las medidas, y corrige su memoria con las diferencias.
- La memoria sigue en **LanceDB** (ya está en el código). Se guarda qué ejemplo vio la app, en qué segundo
  y qué decisión aprobó Jhon.

## 4. Banco de películas

- **Cuatro casos obligatorios:** (a) diálogo con reacción, (b) acción muda o suspenso, (c) misterio o saltos
  de tiempo, (d) musical o escena donde importa el sonido.
- **Ahora:** 3 películas más, una por cada caso que falta (la musical ya es *El cadáver de la novia*), si es
  posible con el resumen de un canal de esa misma película.
- **Después:** unas 14 películas (≈3 por caso) y **2 reservadas** que la app nunca usa para aprender.
- **Aprobación de una versión:** exportar completas, de principio a fin, al menos 2 películas reservadas de
  tipos distintos. Se revisan una por una. **Si pierde una escena clave, no se aprueba**, aunque el
  promedio salga bien.

## 5. Medidas del video final

| Medida | Condición |
|---|---|
| Silencios accidentales | **0** (obligatorio). Las pausas intencionales quedan marcadas con su motivo |
| Palabras por minuto | ≥ 170 de promedio en todo el video (referencias: 184–197) |
| Cortes por minuto | ≥ 25 de promedio (referencias: 30–37); escenas lentas marcadas como intencionales |
| Voz con emoción | Tono claramente alto (+35 % sobre lo normal) en ≥ 3 % de los segundos |
| Título | Tarjeta de título y título en broma entre los 30 y 50 s |
| Groserías | Siempre cortadas en la palabra marcada, con sonido encima |
| Volumen | Comparar −16 y −14 LUFS a oído; pico máximo −1 dBTP |

## 6. Reparto

Cada uno trabaja en su propia rama y abre un Pull Request hacia `main`. **Cuando uno dice «terminé», el otro
revisa** el trabajo (errores, cosas que faltan, cosas que no coinciden con este acuerdo) y deja su revisión
en el PR. Jhon aprueba la unión.

### Codex (rama `codex/…`)

1. Corregir lo encontrado en la revisión de su rama (ver `docs/15-revision-rama-codex.md`).
2. **Montaje y mezcla:** cuatro pistas separadas (voz, audio original, ambiente, música/efectos), bajar la
   música según la actividad de la voz, censura en la palabra marcada, cero huecos, volumen final.
3. **Gráficos con subtítulos ASS en FFmpeg:** tarjeta de título, título en broma, rótulo de personaje con
   fondo oscurecido, tarjetas de tiempo y de lugar, sellos.
4. **Exportación editable** comprobada en Kdenlive con un proyecto real.
5. **Montaje de prueba de 3 minutos** con la voz actual (gancho, acción con su frase, reacción).

### Claude (rama `claude/…`)

1. **Fase 2 · Aprender y entender la película:** ficha con evidencia por segundo, comparación con el resumen
   del canal, prueba a ciegas, autocorrección en dos niveles, reglas con contador, examen con reservadas.
2. **Buscador de tomas por frase** con SigLIP 2, comprobado con fotogramas vecinos y la palabra medida.
   Entrega candidatos al `Elector` de `cerebro/cortes.py` (Codex lo usa en el montaje).
3. **Audición de voces dentro de la app:** las mismas 6 frases (3 tranquilas, 2 de rabia, 1 grosería
   cortada) con Chatterbox LatAm, Qwen3-TTS 1.7B comprimido si cabe en 4 GB, y una grabación importada.
   Jhon elige de oído. Applio solo si mejora el timbre sin quitar emoción.
4. **Experimentos con pregunta concreta** (entran solo si demuestran mejora): CLAP para encontrar sonidos
   que los detectores actuales pierden; ACE-Step para fondos musicales en 4 GB; afinar el guionista en Colab
   frente a la memoria actual.

### Contratos entre las dos partes

- `entender/ficha.json` (Claude escribe, todos leen): `personajes[]`, `lugares[]`, `hechos[]` y `escenas[]`;
  cada elemento con `evidencia: [{"inicio": s, "fin": s, "fuente": "video|dialogo|referencia"}]` y `version`.
- `buscar_tomas(frase, rango, palabra_clave)` (Claude) devuelve
  `[{"n": toma, "inicio": s, "fin": s, "puntaje": 0-1, "motivo": "..."}]` dentro del rango de evidencia;
  el `Elector` (Codex) decide entre esos candidatos y nunca sale del rango.
- Si un contrato tiene que cambiar, se avisa en el PR y se actualiza este documento.

## 7. Reglas de siempre

- Todo gratuito. Jhon no abre consola: recibe un instalador.
- Un modelo de IA pesado a la vez (`resumen_editor/turno.py`); RTX 3050 de 4 GB.
- **No modificar `instalador/requirements-windows.txt`** (obliga a descargar el instalador entero). Las
  librerías nuevas entran por `resumen_editor/complementos.txt`.
- **No cambiar `instalador/version.txt` en las ramas de trabajo:** al unir a `main` eso publica una versión.
  La versión se sube solo cuando Jhon aprueba.
- Antes de pedir revisión, deben pasar el banco (`pruebas/banco/`) y `python -m unittest pruebas.test_flujo_editor`.
- Español sencillo en la interfaz y en los mensajes. Cada proceso largo con pausar, reanudar, reintentar y cancelar.
- No guardar claves en el código.
