"""Fase 2 · Prueba a ciegas: comparar nuestro resumen con el de un canal, sobre el tiempo de la película.

Los dos resúmenes se alinean primero con la película (`alinear.alinear`). Así se compara lo que importa:
qué partes de la película usó el canal y cuáles usamos nosotros, sin importar cómo las cortó cada uno.

Qué mide:
- **Faltan:** escenas a las que el canal dio tiempo y nosotros no mostramos (posibles escenas clave).
- **Sobran:** tramos largos que nosotros usamos y el canal saltó.
- **Adelantadas:** partes del final de la película que nosotros mostramos temprano (fuera del gancho):
  riesgo de revelar antes de tiempo.
- **Reparto:** cuánto tiempo del resumen va a cada tercio de la película.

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


def comparar(canal: dict, nuestro: dict, ficha: dict | None = None) -> dict:
    """`canal` y `nuestro` son salidas de `alinear.alinear` contra la misma película."""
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

    faltan = []
    for e in escenas_c:
        largo = e["pelicula_fin"] - e["pelicula_inicio"]
        if e["pantalla_canal"] < MIN_FALTA_S or largo <= 0:
            continue
        cubierto = _cruce(e["pelicula_inicio"], e["pelicula_fin"], usado_n) / largo
        if cubierto < CUBIERTO:
            faltan.append({**e, "cubierto": round(cubierto, 2), "hechos": _hechos(ficha, e)})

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
    return {"escenas_canal": escenas_c, "faltan": faltan, "faltan_claves": claves, "sobran": sobran,
            "adelantadas": adelantadas, "reparto_canal": reparto(tc), "reparto_nuestro": reparto(tn),
            "cobertura_escenas_canal": round(100 * (1 - perdido / elegido), 1),
            "aprobado": not claves and not adelantadas}


def _hechos(ficha: dict | None, e: dict) -> list[int]:
    """Hechos de la ficha que caen en esa parte de la película (si la ficha está en tiempo de película)."""
    if not ficha or ficha.get("tiempo") != "pelicula":
        return []
    return [h["id"] for h in ficha.get("hechos", [])
            if h["inicio"] < e["pelicula_fin"] and h["fin"] > e["pelicula_inicio"]]


def retroalimentar(informe: dict, decisiones: list[dict], pelicula: str) -> list[dict]:
    """Suma aciertos y fallos a las reglas que tomaron cada decisión de nuestro resumen.

    `decisiones`: [{"regla": id, "pelicula_inicio": s, "pelicula_fin": s}] — qué regla eligió mostrar ese tramo.
    Acierto: el canal también usó ese tramo. Fallo: el tramo está entre los que «sobran».
    Las decisiones sobre tramos dudosos (ni usados ni sobrantes) no cuentan.
    """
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
