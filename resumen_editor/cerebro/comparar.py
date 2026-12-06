"""Fase 2 · Prueba a ciegas: comparar nuestro resumen con el de un canal, sobre el tiempo de la película.

Los dos resúmenes se alinean primero con la película (`alinear.alinear`). Así se compara lo que importa:
qué partes de la película usó el canal y cuáles usamos nosotros, sin importar cómo las cortó cada uno.

Qué mide:
- **Faltan:** escenas a las que el canal dio tiempo y nosotros no mostramos (posibles escenas clave).
- **Sobran:** tramos largos que nosotros usamos y el canal saltó.
- **Adelantadas:** partes del final de la película que nosotros mostramos temprano (fuera del gancho):
  riesgo de revelar antes de tiempo.
- **Reparto:** cuánto tiempo del resumen va a cada tercio de la película.
- **Hechos clave de la ficha:** cada hecho con importancia 4 o más debe verse en nuestro resumen. Se revisa
  aparte del canal: aunque el canal le diera poco tiempo, perder un hecho clave reprueba.

El informe tiene tres estados: «aprobado», «reprobado» o «indeterminado». Es indeterminado cuando no hay con
qué juzgar: la alineación encontró muy poca película en alguno de los dos resúmenes, o no hay ficha para
revisar los hechos clave, o algún hecho clave no se pudo ubicar en la película. Un informe indeterminado
nunca suma ni resta a las reglas.

Después, `retroalimentar` usa ese informe para sumar aciertos o fallos a las reglas que tomaron cada
decisión (ver `reglas.py`). Nada aquí depende de una película concreta.
"""
from __future__ import annotations

from . import reglas

MIN_FALTA_S = 3.0        # el canal le dio al menos esto de pantalla para contarla como escena elegida
CLAVE_S = 8.0            # si el canal le dio esto o más, es escena clave: perderla reprueba
MIN_SOBRA_S = 8.0        # tramo nuestro (en tiempo de película) que el canal saltó por completo
CUBIERTO = 0.3           # fracción mínima que debemos cubrir de una escena del canal
GANCHO_S = 60.0          # en el gancho se permite adelantar imágenes del final
FINAL = 0.8              # a partir de aquí, la película está en su desenlace
MIN_PELICULA = 30.0      # % mínimo del resumen que debe reconocerse como película para poder juzgar
IMPORTANCIA_CLAVE = 4    # hechos de la ficha con esta importancia o más son imprescindibles


def _unir(intervalos: list[tuple[float, float]], hueco: float = 1.0) -> list[list[float]]:
    out: list[list[float]] = []
    for a, b in sorted(intervalos):
        if out and a <= out[-1][1] + hueco:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _cruce(a: float, b: float, lista: list[list[float]]) -> float:
    return sum(max(0.0, min(b, y) - max(a, x)) for x, y in lista)


def _de_pelicula(al: dict) -> list[dict]:
    return [t for t in al["tramos"] if t["tipo"] == "pelicula"]


def faltan_claves(faltan: list[dict], minimo_s: float = CLAVE_S) -> list[dict]:
    """Las escenas que faltan y que el canal trató como importantes (les dio bastante pantalla).
    Una sola de estas reprueba la película, aunque el promedio salga bien (acuerdo, docs/14)."""
    return [f for f in faltan if f["pantalla_canal"] >= minimo_s]


def hechos_en_pelicula(ficha: dict | None, alineacion: dict | None) -> list[dict]:
    """Pasa los hechos de la ficha al tiempo de la película.

    La ficha se arma sobre el resumen de Resumen Labs (tiempo del resumen). `alineacion` es la salida de
    `alinear.alinear` de ESE mismo resumen. Si la ficha ya trae `"tiempo": "pelicula"`, se usa tal cual.
    Cada hecho sale con `tramos` (intervalos en la película); queda vacío si no se pudo ubicar.
    """
    if not ficha:
        return []
    salida = []
    for h in ficha.get("hechos", []):
        a, b = float(h["inicio"]), float(h["fin"])
        if ficha.get("tiempo") == "pelicula":
            tramos = [[a, b]]
        elif alineacion:
            tramos = []
            for t in _de_pelicula(alineacion):
                x, y = max(a, t["resumen_inicio"]), min(b, t["resumen_fin"])
                if y > x:
                    d = t["pelicula_inicio"] - t["resumen_inicio"]
                    tramos.append((x + d, y + d))
            tramos = _unir(tramos)
        else:
            tramos = []
        salida.append({"id": h["id"], "que_pasa": h.get("que_pasa", ""), "importancia": int(h.get("importancia", 3)),
                       "tramos": [[round(x, 2), round(y, 2)] for x, y in tramos]})
    return salida


def comparar(canal: dict, nuestro: dict, ficha: dict | None = None, ficha_alineacion: dict | None = None) -> dict:
    """`canal` y `nuestro` son salidas de `alinear.alinear` contra la misma película.

    `ficha` es la ficha de la película (`ficha.py`); `ficha_alineacion`, la alineación del resumen sobre el
    que se armó, para pasar sus hechos al tiempo de la película. Sin ficha el informe queda indeterminado.
    """
    dur_p = canal.get("duracion_pelicula") or nuestro.get("duracion_pelicula") or 1.0
    tc, tn = _de_pelicula(canal), _de_pelicula(nuestro)
    usado_c = _unir([(t["pelicula_inicio"], t["pelicula_fin"]) for t in tc])
    usado_n = _unir([(t["pelicula_inicio"], t["pelicula_fin"]) for t in tn])

    escenas_c = []  # tramos de película que usó el canal, con el tiempo de pantalla que les dio
    for a, b in usado_c:
        suyos = [t for t in tc if t["pelicula_inicio"] < b and t["pelicula_fin"] > a]
        escenas_c.append({"pelicula_inicio": round(a, 2), "pelicula_fin": round(b, 2),
                          "pantalla_canal": round(sum(t["resumen_fin"] - t["resumen_inicio"] for t in suyos), 2),
                          "en_resumen_canal": round(min(t["resumen_inicio"] for t in suyos), 2)})

    hechos = hechos_en_pelicula(ficha, ficha_alineacion)
    faltan = []
    for e in escenas_c:
        largo = e["pelicula_fin"] - e["pelicula_inicio"]
        if e["pantalla_canal"] < MIN_FALTA_S or largo <= 0:
            continue
        cubierto = _cruce(e["pelicula_inicio"], e["pelicula_fin"], usado_n) / largo
        if cubierto < CUBIERTO:
            faltan.append({**e, "cubierto": round(cubierto, 2), "hechos": _hechos(hechos, e)})

    sobran = [{"pelicula_inicio": round(a, 2), "pelicula_fin": round(b, 2)}
              for a, b in usado_n if b - a >= MIN_SOBRA_S and _cruce(a, b, usado_c) == 0]

    adelantadas = []
    dur_n = max(nuestro.get("duracion_resumen") or 1.0, 1.0)
    for t in tn:
        if t["resumen_inicio"] < GANCHO_S:
            continue
        if t["pelicula_inicio"] / dur_p >= FINAL and t["resumen_inicio"] / dur_n < 0.5:
            adelantadas.append({"resumen_inicio": t["resumen_inicio"], "pelicula_inicio": t["pelicula_inicio"],
                                "detalle": "muestra el desenlace en la primera mitad del resumen"})

    def reparto(ts: list[dict]) -> list[float]:
        total = sum(t["resumen_fin"] - t["resumen_inicio"] for t in ts) or 1.0
        tercios = [0.0, 0.0, 0.0]
        for t in ts:
            tercios[min(2, int(3 * t["pelicula_inicio"] / dur_p))] += t["resumen_fin"] - t["resumen_inicio"]
        return [round(100 * x / total, 1) for x in tercios]

    elegido = sum(e["pantalla_canal"] for e in escenas_c if e["pantalla_canal"] >= MIN_FALTA_S) or 1.0
    perdido = sum(f["pantalla_canal"] for f in faltan)
    claves = faltan_claves(faltan)

    # hechos imprescindibles de la ficha: se revisan aparte, sin depender de cuánto tiempo les dio el canal
    hechos_faltan, sin_ubicar = [], []
    for h in hechos:
        if h["importancia"] < IMPORTANCIA_CLAVE:
            continue
        largo = sum(y - x for x, y in h["tramos"])
        if largo <= 0:
            sin_ubicar.append({"id": h["id"], "que_pasa": h["que_pasa"]})
            continue
        visto = sum(_cruce(x, y, usado_n) for x, y in h["tramos"]) / largo
        if visto < CUBIERTO:
            hechos_faltan.append({"id": h["id"], "que_pasa": h["que_pasa"], "tramos": h["tramos"],
                                  "cubierto": round(visto, 2)})

    motivos = []
    for nombre, al in (("del canal", canal), ("nuestro", nuestro)):
        if (al.get("porcentaje_pelicula") or 0) < MIN_PELICULA:
            motivos.append(f"en el resumen {nombre} solo se reconoció {al.get('porcentaje_pelicula') or 0} % "
                           f"de película (mínimo {MIN_PELICULA:.0f} %)")
    if not [e for e in escenas_c if e["pantalla_canal"] >= MIN_FALTA_S]:
        motivos.append("no se reconoció ninguna escena elegida por el canal")
    if not ficha:
        motivos.append("no hay ficha de la película: no se revisaron los hechos clave")
    elif sin_ubicar:
        motivos.append(f"{len(sin_ubicar)} hecho(s) clave no se pudieron ubicar en la película")

    if motivos:
        estado = "indeterminado"
    elif claves or hechos_faltan or adelantadas:
        estado = "reprobado"
    else:
        estado = "aprobado"
    return {"escenas_canal": escenas_c, "faltan": faltan, "faltan_claves": claves, "sobran": sobran,
            "adelantadas": adelantadas, "reparto_canal": reparto(tc), "reparto_nuestro": reparto(tn),
            "hechos_clave_faltan": hechos_faltan, "hechos_clave_sin_ubicar": sin_ubicar,
            "cobertura_escenas_canal": round(100 * (1 - perdido / elegido), 1),
            "estado": estado, "motivos_indeterminado": motivos,
            "aprobado": True if estado == "aprobado" else False if estado == "reprobado" else None}


def _hechos(hechos: list[dict], e: dict) -> list[int]:
    """Hechos de la ficha (ya en tiempo de película) que caen en esa parte de la película."""
    return [h["id"] for h in hechos
            if any(x < e["pelicula_fin"] and y > e["pelicula_inicio"] for x, y in h["tramos"])]


def retroalimentar(informe: dict, decisiones: list[dict], pelicula: str) -> list[dict]:
    """Suma aciertos y fallos a las reglas que tomaron cada decisión de nuestro resumen.

    `decisiones`: [{"regla": id, "pelicula_inicio": s, "pelicula_fin": s}] — qué regla eligió mostrar ese tramo.
    Acierto: el canal también usó ese tramo. Fallo: el tramo está entre los que «sobran».
    Las decisiones sobre tramos dudosos (ni usados ni sobrantes) no cuentan.
    Un informe «indeterminado» no se usa: sin evidencia no se premia ni se castiga ninguna regla.
    """
    if informe.get("estado") == "indeterminado":
        return []
    usado_c = _unir([(e["pelicula_inicio"], e["pelicula_fin"]) for e in informe["escenas_canal"]])
    sobran = [[s["pelicula_inicio"], s["pelicula_fin"]] for s in informe["sobran"]]
    hechas = []
    for d in decisiones:
        a, b = float(d["pelicula_inicio"]), float(d["pelicula_fin"])
        if b <= a or not d.get("regla"):
            continue
        if _cruce(a, b, usado_c) >= 0.5 * (b - a):
            ok = True
        elif _cruce(a, b, sobran) >= 0.5 * (b - a):
            ok = False
        else:
            continue
        nuevo = reglas.registrar(d["regla"], pelicula, ok, segundo=a,
                                 nota="el canal también lo usó" if ok else "el canal lo saltó")
        hechas.append({"regla": d["regla"], "acierto": ok, "segundo": a, "estado": nuevo})
    return hechas
