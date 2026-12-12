"""Elegir y cortar las tomas para cada frase de la narración nueva.

Reglas (de lo aprendido y de lo que Jhon rechazó en el primer montaje):
  - Se usan las tomas reales detectadas en el video de la App 1, nunca trozos partidos al azar.
  - Se descartan las tomas malas del diagnóstico (negro, repetidas) y lo que no es película.
  - Una toma no se repite en todo el video. Si a una frase le falta imagen, se toman tomas vecinas
    sin usar (las más cercanas en el tiempo de la historia), no se recicla la misma.
  - Los cortes caen al final de una palabra, con duraciones que varían alrededor de la mediana de
    las referencias (nada de duraciones idénticas, que se notan mecánicas).
  - De cada toma se usa su parte central, donde suele estar la acción.
"""
from __future__ import annotations

import math
import random
import re

from ..guion import validar_ancla

MALOS = {"negro", "toma_repetida", "fuera_de_evidencia"}
NO_PELICULA = {"pantalla_negra", "autopromocion", "tarjeta_texto", "otro"}


def _tiempos_de_palabras(texto: str, dur: float) -> list[float]:
    """Final aproximado de cada palabra dentro del audio de la frase (las comas y puntos pesan más)."""
    palabras = texto.split()
    if not palabras:
        return [dur]
    pesos = [len(p) + 1 + (4 if re.search(r"[.!?…]$", p) else 2 if p.endswith(",") else 0) for p in palabras]
    total = sum(pesos)
    acum, fines = 0.0, []
    for w in pesos:
        acum += w
        fines.append(dur * acum / total)
    return fines


class Elector:
    def __init__(self, tomas: list[dict], vistas: list[dict], diagnostico: dict, manual: dict,
                 semilla: int = 7, excluidos=()):
        malos = [(p["inicio"], p["fin"]) for p in diagnostico.get("problemas", []) if p["tipo"] in MALOS]
        tipo = {v["n"]: v["tipo"] for v in vistas}
        ajeno = {v["n"] for v in vistas  # tomas con la mascota u otro elemento de un canal ajeno encima
                 if any(re.search(r"personaje|mascota|avatar|logo|canal", s_["que"], re.I) for s_ in v.get("superpuesto", []))}
        self.tomas = [t for t in tomas
                      if tipo.get(t["n"], "pelicula") not in NO_PELICULA and t["n"] not in ajeno
                      and not any(a <= t["inicio"] + 0.05 and t["fin"] - 0.05 <= b for a, b in malos)
                      and t["fin"] - t["inicio"] >= 0.5]
        self.usadas: set[int] = set()
        med = (manual.get("duracion_toma_mediana") or {}).get("mediana") or 1.5
        tope = (manual.get("duracion_toma_max") or {}).get("mediana") or 2.6
        self.mediana, self.tope = float(med), float(max(tope, med * 1.3))
        self.azar = random.Random(semilla)
        self.excluidos = sorted((e["inicio"], e["fin"]) for e in excluidos)

    def _candidatas(self, fuentes: list[tuple[float, float]], necesito: float) -> list[dict]:
        unidos = []
        for a, b in sorted(fuentes):
            if not math.isfinite(a) or not math.isfinite(b) or a < 0 or b <= a:
                raise ValueError("La frase tiene un intervalo de evidencia inválido.")
            if unidos and a <= unidos[-1][1]:
                unidos[-1] = (unidos[-1][0], max(b, unidos[-1][1]))
            else:
                unidos.append((a, b))
        candidatas = []
        for t in self.tomas:
            for a, b in unidos:
                inicio, fin = max(a, t["inicio"]), min(b, t["fin"])
                for ex_a, ex_b in self.excluidos:
                    if ex_b <= inicio or ex_a >= fin:
                        continue
                    if ex_a - inicio >= 1 / 30:
                        candidatas.append({**t, "inicio": inicio, "fin": ex_a})
                    inicio = max(inicio, ex_b)
                    if inicio >= fin:
                        break
                if fin - inicio >= 1 / 30:
                    candidatas.append({**t, "inicio": inicio, "fin": fin})
        candidatas.sort(key=lambda t: t["inicio"])
        nuevas = [t for t in candidatas if t["n"] not in self.usadas]
        if sum(t["fin"] - t["inicio"] for t in nuevas) >= necesito:
            return nuevas
        return candidatas

    @staticmethod
    def _rellenar_lado(candidatas, borde, duracion, antes):
        """Toma material comprobado desde el borde hacia fuera, sin reutilizar segundos."""
        trozos = []
        orden = reversed(candidatas) if antes else iter(candidatas)
        for t in orden:
            disponible = borde - t["inicio"] if antes else t["fin"] - borde
            if disponible <= 0 or duracion <= 1e-6:
                continue
            if antes:
                fin = min(borde, t["fin"])
                ini = max(t["inicio"], fin - duracion)
                siguiente = ini
            else:
                ini = max(borde, t["inicio"])
                fin = min(t["fin"], ini + duracion)
                siguiente = fin
            if fin <= ini:
                continue
            trozos.append((ini, fin, t["n"]))
            duracion -= fin - ini
            borde = siguiente
        if duracion > 1e-6:
            return None
        return list(reversed(trozos)) if antes else trozos

    def _elegir_ancla(self, candidatas, dur, ancla, reservar, preferida=None):
        marca = validar_ancla(ancla)
        inicio, fin, voz = marca["inicio"], marca["fin"], marca["voz"]
        accion = fin - inicio
        if accion + 1e-6 < 1 / 30:
            raise ValueError("El momento imprescindible debe cubrir al menos un fotograma.")
        despues = dur - voz - accion
        if despues < -1e-6:
            raise ValueError("La acción imprescindible no cabe en la voz. Acorta la marca o ajusta su momento.")
        a, b = preferida if preferida is not None else (-math.inf, math.inf)
        if not a - 1e-6 <= inicio < fin <= b + 1e-6:
            raise ValueError("La toma elegida no contiene el momento imprescindible.")
        opciones = [t for t in candidatas if t["inicio"] - 1e-6 <= inicio < fin <= t["fin"] + 1e-6]
        if not opciones:
            raise ValueError("El momento imprescindible no está completo en una toma de la evidencia.")
        for t in opciones:
            desde = max(inicio - voz, t["inicio"], a)
            hasta = min(fin + despues, t["fin"], b)
            izq = self._rellenar_lado(candidatas, desde, voz - (inicio - desde), True)
            der = self._rellenar_lado(candidatas, hasta, despues - (hasta - fin), False)
            if izq is None or der is None:
                continue
            piezas = [*izq, (desde, hasta, t["n"]), *der]
            if reservar:
                self.usadas.update(n for _, _, n in piezas)
            unidos = []
            for x, y, n in piezas:
                if unidos and unidos[-1][2] == n and abs(unidos[-1][1] - x) <= 1e-6:
                    unidos[-1] = (unidos[-1][0], y, n)
                else:
                    unidos.append((x, y, n))
            return [(x, y) for x, y, _ in unidos]
        raise ValueError("Falta imagen comprobada antes o después del momento imprescindible. Revisa su tramo.")

    def elegir(self, fuentes: list[tuple[float, float]], texto: str, dur: float,
               reservar: bool = True, tiempos=None, ancla=None, toma_preferida=None) -> list[tuple[float, float]]:
        """reservar=False para el gancho: sus tomas pueden volver a salir cuando la historia llegue ahí."""
        if ancla is not None:
            return self._elegir_ancla(self._candidatas(fuentes, math.inf), dur, ancla, reservar, toma_preferida)
        n_ideal = max(1, round(dur / self.mediana))
        cand = self._candidatas(fuentes, dur)
        disponible = sum(t["fin"] - t["inicio"] for t in cand)
        if not cand or disponible + 0.002 < dur:
            raise ValueError(f"Faltan {max(0, dur - disponible):.2f} s de imagen dentro de la evidencia: «{texto[:110]}».")
        if len(cand) > n_ideal:  # se reparten a lo largo del tramo para seguir el orden de la historia
            paso = len(cand) / n_ideal
            repartidas = [cand[int(i * paso + paso / 2)] for i in range(n_ideal)]
            if sum(t["fin"] - t["inicio"] for t in repartidas) >= dur:
                cand = repartidas
        fines = tiempos or _tiempos_de_palabras(texto, dur)
        cortes, t_prev = [], 0.0
        for k in range(1, len(cand)):
            objetivo = t_prev + (dur - t_prev) / (len(cand) - k + 1) * self.azar.uniform(0.75, 1.25)
            mejor = min(fines, key=lambda f: abs(f - objetivo))
            if mejor - t_prev < 0.6 or dur - mejor < 0.6:
                mejor = objetivo
            cortes.append(mejor)
            t_prev = mejor
        bordes = [0.0] + cortes + [dur]
        trozos: list[tuple[float, float]] = []
        usado = 0.0
        for t, b in zip(cand, bordes[1:]):
            if usado >= dur:
                break
            largo = min(max(0.0, b - usado), dur - usado)
            disp = t["fin"] - t["inicio"]
            usar = min(largo, disp)
            if usar < 1 / 30:
                continue
            ini = t["inicio"] + (disp - usar) / 2
            trozos.append([ini, ini + usar, t])
            usado += usar
        for pieza in trozos:
            ini, fin, toma = pieza
            izq = min(ini - toma["inicio"], max(0, dur - usado))
            der = min(toma["fin"] - fin, max(0, dur - usado - izq))
            pieza[0], pieza[1] = ini - izq, fin + der
            usado += izq + der
        if dur - usado > 0.04:
            raise ValueError(f"Faltan {dur - usado:.2f} s de imagen para «{texto[:110]}».")
        for _, _, t in trozos:
            if reservar:
                self.usadas.add(t["n"])
        return [(a, b) for a, b, _ in trozos]
