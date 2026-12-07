"""Fase 2 · Encontrar de qué parte de la película sale cada momento de un resumen.

Sirve para dos cosas:
- Con el resumen de un canal (FERDAN, Así Pasó…) de la misma película: saber qué escenas eligió el
  profesional, en qué orden y cuánto tiempo les dio.
- Con nuestro propio resumen: saber qué escenas usamos nosotros, para compararlos.

Cómo: se toma una «huella» pequeña (9×8 en gris) de cada fotograma, 2 por segundo, del resumen y de la
película, y se busca la más parecida. Los canales espejan muchos planos, así que también se compara con la
huella del fotograma volteado. Los momentos sin pareja (el muñeco del canal, tarjetas, memes) quedan
marcados como «no es película». Una sola llamada a FFmpeg por video; corre en el procesador.
"""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import numpy as np

FPS = 2.0
UMBRAL = 12          # bits distintos (de 64) para aceptar una pareja
SALTO_MAX_S = 4.0     # si la película salta más que esto entre dos muestras, empieza otro tramo
RECORTES = (0.8, 0.89, 1.0)  # resumen acercado 1,1× y 1,25× (zoom de los canales): se mira un recorte más amplio
VERSION_HUELLAS = "dhash9x8-gris-centro0.8-v1"  # cambiarla si cambia cómo se calculan las huellas
_POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def _bits_a_u64(b: np.ndarray) -> np.ndarray:
    """(n, 64) booleanos → (n,) uint64."""
    return np.packbits(b.astype(np.uint8), axis=1).view(">u8").reshape(-1).astype(np.uint64)


def huellas(video: Path, fps: float = FPS, recorte: float = 0.8) -> dict:
    """Huella normal y espejada de cada muestra. `recorte` usa solo el centro del cuadro (quita bordes,
    marcas de agua y franjas negras, que cambian de un canal a otro)."""
    filtro = (f"fps={fps},crop=iw*{recorte}:ih*{recorte},scale=9:8:flags=area,format=gray")
    datos = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(video), "-vf", filtro,
                            "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    g = np.frombuffer(datos, np.uint8).reshape(-1, 8, 9).astype(np.int16)
    normal = (g[:, :, 1:] > g[:, :, :-1]).reshape(-1, 64)
    gv = g[:, :, ::-1]
    espejo = (gv[:, :, 1:] > gv[:, :, :-1]).reshape(-1, 64)
    plano = (g.max(axis=(1, 2)) - g.min(axis=(1, 2))) < 12  # cuadros casi lisos (negro, un color) no se comparan
    return {"fps": fps, "normal": _bits_a_u64(normal), "espejo": _bits_a_u64(espejo), "plano": plano}


def _distancias(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Matriz de bits distintos entre cada huella de `a` y cada una de `b`."""
    x = np.bitwise_xor(a[:, None], b[None, :])
    return _POP[x.view(np.uint8).reshape(len(a), len(b), 8)].sum(axis=2, dtype=np.uint16)


def emparejar(resumen: dict | list[dict], pelicula: dict, umbral: int = UMBRAL, bloque: int = 256,
              k: int = 6) -> list[dict]:
    """Para cada muestra del resumen: el segundo de la película más parecido, si se parece lo suficiente.

    `resumen` puede ser una lista de huellas del mismo video con distintos recortes (los canales acercan la
    imagen): se usa la mejor. Entre las `k` parejas más parecidas se prefiere la que sigue el orden de la
    película respecto a la muestra anterior, si es casi igual de buena.
    """
    variantes = resumen if isinstance(resumen, list) else [resumen]
    base = variantes[0]
    pel = pelicula["normal"]
    n = len(base["normal"])
    paso_p = 1 / pelicula["fps"]
    salida, previo = [], None
    for i0 in range(0, n, bloque):
        mejores = []
        for v in variantes:
            for clave, es_espejo in (("normal", False), ("espejo", True)):
                d = _distancias(v[clave][i0:i0 + bloque], pel)
                mejores.append((d, es_espejo))
        for kk in range(min(bloque, n - i0)):
            i = i0 + kk
            cand = []
            for d, es_espejo in mejores:
                fila = d[kk]
                idx = np.argpartition(fila, min(k, len(fila) - 1))[:k]
                cand += [(int(fila[j]), int(j), es_espejo) for j in idx]
            cand.sort()
            d0, j0, e0 = cand[0]
            if previo is not None:
                esperado = previo + (1 / base["fps"]) / paso_p
                cerca = [c for c in cand if c[0] <= d0 + 3 and abs(c[1] - esperado) <= 2]
                if cerca:
                    d0, j0, e0 = min(cerca, key=lambda c: (abs(c[1] - esperado), c[0]))
            ok = d0 <= umbral and not base["plano"][i] and not pelicula["plano"][j0]
            previo = j0 if ok else None
            salida.append({"t": i / base["fps"], "pelicula": j0 / pelicula["fps"] if ok else None,
                           "distancia": d0, "espejo": bool(e0 and ok)})
    return salida


def tramos(parejas: list[dict], paso: float = 1 / FPS) -> list[dict]:
    """Junta muestras seguidas que avanzan juntas en la película en tramos «del resumen ← de la película»."""
    out: list[dict] = []
    for p in parejas:
        t, pel = p["t"], p["pelicula"]
        ult = out[-1] if out else None
        if pel is None:
            if ult and ult["tipo"] == "no_pelicula" and t - ult["resumen_fin"] <= paso * 1.5:
                ult["resumen_fin"] = t + paso
            else:
                out.append({"tipo": "no_pelicula", "resumen_inicio": t, "resumen_fin": t + paso})
            continue
        sigue = (ult and ult["tipo"] == "pelicula" and t - ult["resumen_fin"] <= paso * 1.5
                 and -paso * 2 <= pel - ult["pelicula_fin"] <= SALTO_MAX_S)
        if sigue:
            ult["resumen_fin"] = t + paso
            ult["pelicula_fin"] = max(ult["pelicula_fin"], pel + paso)
            ult["_d"].append(p["distancia"])
            ult["_e"].append(p["espejo"])
        else:
            out.append({"tipo": "pelicula", "resumen_inicio": t, "resumen_fin": t + paso,
                        "pelicula_inicio": pel, "pelicula_fin": pel + paso, "_d": [p["distancia"]], "_e": [p["espejo"]]})
    limpio = []
    for x in out:
        if x["tipo"] == "pelicula":
            d, e = x.pop("_d"), x.pop("_e")
            if len(d) == 1 and limpio and limpio[-1]["tipo"] == "no_pelicula":
                # una sola muestra suelta suele ser una coincidencia por azar: se cuenta como «no es película»
                limpio[-1]["resumen_fin"] = x["resumen_fin"]
                continue
            x["parecido"] = round(1 - float(np.mean(d)) / 64, 3)
            x["espejado"] = sum(e) > len(e) / 2
        for k in ("resumen_inicio", "resumen_fin", "pelicula_inicio", "pelicula_fin"):
            if k in x:
                x[k] = round(x[k], 2)
        limpio.append(x)
    return limpio


def firma_medio(video: Path) -> str:
    """Identifica un archivo de video por su tamaño y su contenido (primer y último MB), más la versión del
    cálculo de huellas. No depende del nombre ni de la fecha: copiar la película no invalida la caché,
    pero otra película (o la misma recortada) sí."""
    video = Path(video)
    if not video.is_file():
        raise FileNotFoundError(f"No se encuentra la película: {video}")
    tam = video.stat().st_size
    h = hashlib.sha256(f"{VERSION_HUELLAS}|{FPS}|{tam}|".encode())
    with video.open("rb") as f:
        h.update(f.read(1 << 20))
        if tam > 2 << 20:
            f.seek(-(1 << 20), 2)
            h.update(f.read(1 << 20))
    return h.hexdigest()


def alinear(resumen: Path, pelicula: Path, cache: Path | None = None) -> dict:
    """Alinea un resumen con su película. Si se da `cache`, guarda las huellas de la película para no
    recalcularlas cuando se compare otro resumen de la misma película. La caché lleva la firma de la
    película: si es de otra película o de otra versión del cálculo, se rehace. Si falta la película, avisa."""
    firma = firma_medio(pelicula)
    hp = None
    if cache and Path(cache).exists():
        try:
            z = np.load(cache)
            if "firma" in z.files and str(z["firma"]) == firma:
                hp = {"fps": float(z["fps"]), "normal": z["normal"], "espejo": z["espejo"], "plano": z["plano"]}
        except (OSError, ValueError):
            hp = None  # caché dañada: se rehace
    if hp is None:
        hp = huellas(pelicula)
        if cache:
            np.savez_compressed(cache, firma=np.array(firma), **hp)
    hr = [huellas(resumen, recorte=r) for r in RECORTES]
    ts = tramos(emparejar(hr, hp))
    hr = hr[0]
    dur_r = len(hr["normal"]) / hr["fps"]
    usado = sum(x["resumen_fin"] - x["resumen_inicio"] for x in ts if x["tipo"] == "pelicula")
    return {"tramos": ts, "duracion_resumen": round(dur_r, 2), "duracion_pelicula": round(len(hp["normal"]) / hp["fps"], 2),
            "porcentaje_pelicula": round(100 * usado / dur_r, 1) if dur_r else 0.0}
