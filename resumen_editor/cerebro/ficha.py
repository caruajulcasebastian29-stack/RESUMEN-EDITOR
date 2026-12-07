"""Fase 2 · La ficha de la película: lo que la app sabe de la historia, cada dato con su prueba.

La ficha se arma con el mapa de la historia (`entender.mapa`), las palabras transcritas y las tomas.
Cada personaje, hecho, escena, salto de tiempo y tramo sin diálogo lleva su **evidencia**: el intervalo
del video que lo demuestra y de dónde salió (diálogo, imagen o referencia).

La ficha no se reescribe a ciegas: cada corrección guarda el valor anterior, la prueba nueva y el motivo,
y sube la versión. Así se puede ver por qué la app cambió de opinión y volver atrás si hace falta.

Nada aquí depende de una película concreta: todo sale del material que entrega la App 1.
"""
from __future__ import annotations

import copy
import json
import re
import time
from pathlib import Path

NOMBRE = "ficha.json"

# frases con las que un narrador marca un salto de tiempo o de lugar (en cualquier película)
SALTOS = re.compile(
    r"\b(m[aá]s tarde|al d[ií]a siguiente|a la ma[ñn]ana siguiente|esa noche|esa misma noche|d[ií]as despu[eé]s|"
    r"semanas despu[eé]s|meses despu[eé]s|a[ñn]os despu[eé]s|a[ñn]os antes|tiempo despu[eé]s|"
    r"mientras tanto|por otro lado|de vuelta (en|con)|en otro lugar|horas despu[eé]s|al amanecer|"
    r"flashback|recuerda (que|cuando)|hace (unos )?a[ñn]os)\b", re.IGNORECASE)

SIN_DIALOGO_MIN_S = 4.0  # un tramo sin palabras más largo que esto se marca como «acción muda»


def _ev(inicio: float, fin: float, fuente: str, nota: str = "") -> dict:
    e = {"inicio": round(float(inicio), 2), "fin": round(float(fin), 2), "fuente": fuente}
    if nota:
        e["nota"] = nota
    return e


def _clave(nombre: str) -> str:
    return re.sub(r"\s+", " ", str(nombre).strip().lower())


def _tramos_voz(pal: dict) -> list[tuple[float, float, str]]:
    return [(float(t["inicio"]), float(t["fin"]), t.get("texto", "")) for t in pal.get("tramos", [])]


def construir(mapa: dict, pal: dict, tomas: list[dict], duracion: float) -> dict:
    """Arma la ficha desde cero con el material de la App 1 (no llama a la IA)."""
    hechos = []
    for h in mapa.get("hechos", []):
        ev = [_ev(h["inicio"], h["fin"], "dialogo")]
        if h.get("tomas"):
            ev.append(_ev(h["inicio"], h["fin"], "video", f"tomas {h['tomas'][0]}–{h['tomas'][-1]}"))
        hechos.append({"id": int(h["id"]), "inicio": float(h["inicio"]), "fin": float(h["fin"]),
                       "que_pasa": h["que_pasa"], "personajes": list(h.get("personajes", [])),
                       "emocion": h.get("emocion", ""), "importancia": int(h.get("importancia", 3)),
                       "tomas": list(h.get("tomas", [])), "imagen_coincide": bool(h.get("imagen_coincide", True)),
                       "evidencia": ev})

    personajes = []
    for p in mapa.get("personajes", []):
        clave = _clave(p["nombre"])
        donde = [h for h in hechos if clave in {_clave(x) for x in h["personajes"]}]
        personajes.append({"nombre": p["nombre"], "aspecto": p.get("aspecto", ""), "papel": p.get("papel", ""),
                           "evidencia": [_ev(h["inicio"], h["fin"], "dialogo", f"hecho {h['id']}") for h in donde[:5]]})

    saltos = []
    for a, b, texto in _tramos_voz(pal):
        m = SALTOS.search(texto or "")
        if m:
            saltos.append({"inicio": a, "fin": b, "frase": m.group(0), "evidencia": [_ev(a, b, "dialogo", texto[:120])]})

    mudos = []
    previo = 0.0
    for a, b, _ in sorted(_tramos_voz(pal)) + [(duracion, duracion, "")]:
        if a - previo >= SIN_DIALOGO_MIN_S:
            mudos.append({"inicio": round(previo, 2), "fin": round(a, 2),
                          "evidencia": [_ev(previo, a, "video", "sin palabras transcritas")]})
        previo = max(previo, b)

    return {"version": 1, "duracion": round(float(duracion), 2), "pelicula": mapa.get("pelicula", {}),
            "personajes": personajes, "hechos": hechos, "escenas": _escenas(hechos, saltos), "saltos": saltos,
            "sin_dialogo": mudos, "historial": [], "creada": time.strftime("%Y-%m-%d %H:%M:%S")}


def _escenas(hechos: list[dict], saltos: list[dict]) -> list[dict]:
    """Agrupa hechos seguidos en escenas: corta cuando hay un salto de tiempo o cambian los personajes."""
    escenas: list[dict] = []
    cortes = sorted(s["inicio"] for s in saltos)
    for h in sorted(hechos, key=lambda x: x["inicio"]):
        quien = {_clave(p) for p in h["personajes"]}
        nueva = not escenas
        if escenas:
            e = escenas[-1]
            hubo_salto = any(e["fin"] - 0.5 <= c <= h["inicio"] + 0.5 for c in cortes)
            comparten = bool(quien & {_clave(p) for p in e["personajes"]}) or not quien
            nueva = hubo_salto or not comparten
        if nueva:
            escenas.append({"id": len(escenas) + 1, "inicio": h["inicio"], "fin": h["fin"], "hechos": [h["id"]],
                            "personajes": sorted(set(h["personajes"])), "importancia": h["importancia"]})
        else:
            e = escenas[-1]
            e["fin"] = max(e["fin"], h["fin"])
            e["hechos"].append(h["id"])
            e["personajes"] = sorted(set(e["personajes"]) | set(h["personajes"]))
            e["importancia"] = max(e["importancia"], h["importancia"])
    for e in escenas:
        e["evidencia"] = [_ev(e["inicio"], e["fin"], "dialogo", f"hechos {e['hechos'][0]}–{e['hechos'][-1]}")]
    return escenas


# ---------------------------------------------------------------- guardar, leer y corregir

def guardar(carpeta: Path, ficha: dict) -> Path:
    destino = Path(carpeta) / NOMBRE
    temporal = destino.with_suffix(".tmp")
    temporal.write_text(json.dumps(ficha, ensure_ascii=False, indent=1), encoding="utf-8")
    temporal.replace(destino)  # nunca queda una ficha a medio escribir
    return destino


def leer(carpeta: Path) -> dict | None:
    f = Path(carpeta) / NOMBRE
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def _buscar(ficha: dict, coleccion: str, ident) -> dict:
    lista = ficha.get(coleccion)
    if not isinstance(lista, list):
        raise KeyError(f"La ficha no tiene «{coleccion}».")
    for x in lista:
        if x.get("id") == ident or ("nombre" in x and _clave(x["nombre"]) == _clave(ident)):
            return x
    raise KeyError(f"No hay «{ident}» en {coleccion}.")


def corregir(ficha: dict, coleccion: str, ident, campo: str, nuevo, evidencia: dict, motivo: str,
             autor: str = "app") -> dict:
    """Cambia un dato de la ficha guardando el valor anterior, la prueba nueva y el motivo.

    `evidencia` es obligatoria: sin prueba no se corrige nada. Devuelve la entrada del historial
    (vacía si el valor ya era ese).
    """
    if not evidencia or "inicio" not in evidencia or "fin" not in evidencia:
        raise ValueError("Para corregir la ficha hace falta la evidencia (inicio y fin del momento que lo prueba).")
    if not (0 <= float(evidencia["inicio"]) < float(evidencia["fin"]) <= float(ficha.get("duracion", 1e9)) + 0.5):
        raise ValueError("La evidencia está fuera del video.")
    elemento = _buscar(ficha, coleccion, ident)
    anterior = copy.deepcopy(elemento.get(campo))
    if anterior == nuevo:
        return {}
    elemento[campo] = copy.deepcopy(nuevo)
    ev = _ev(evidencia["inicio"], evidencia["fin"], evidencia.get("fuente", "video"), evidencia.get("nota", ""))
    elemento.setdefault("evidencia", []).append(ev)
    ficha["version"] = int(ficha.get("version", 1)) + 1
    entrada = {"version": ficha["version"], "coleccion": coleccion, "id": ident, "campo": campo,
               "antes": anterior, "despues": copy.deepcopy(nuevo), "evidencia": ev, "motivo": motivo,
               "autor": autor, "cuando": time.strftime("%Y-%m-%d %H:%M:%S")}
    ficha.setdefault("historial", []).append(entrada)
    return entrada


def deshacer(ficha: dict, version: int) -> dict:
    """Vuelve atrás la corrección que creó `version` (queda registrado como una corrección más)."""
    for e in reversed(ficha.get("historial", [])):
        if e["version"] == version:
            return corregir(ficha, e["coleccion"], e["id"], e["campo"], copy.deepcopy(e["antes"]), e["evidencia"],
                            f"Deshecho: {e['motivo']}", autor="jhon")
    raise KeyError(f"No hay corrección con la versión {version}.")


# ---------------------------------------------------------------- autorrevisión

def revisar(ficha: dict) -> list[dict]:
    """Busca contradicciones en la ficha. Cada aviso dice qué está mal y dónde mirar."""
    avisos = []
    dur = float(ficha.get("duracion", 1e9))
    nombres = {_clave(p["nombre"]) for p in ficha.get("personajes", [])}

    def aviso(tipo, h, detalle, fin=None):
        avisos.append({"tipo": tipo, "id": h["id"], "inicio": h["inicio"], "fin": fin if fin is not None else h["fin"],
                       "detalle": detalle})

    for h in ficha.get("hechos", []):
        if not (0 <= h["inicio"] < h["fin"] <= dur + 0.5):
            aviso("fuera_del_video", h, "el hecho cae fuera del video")
        for p in h["personajes"]:
            if _clave(p) not in nombres:
                aviso("personaje_desconocido", h, f"«{p}» no está en la lista de personajes")
        if not h.get("evidencia"):
            aviso("sin_evidencia", h, "el hecho no tiene prueba")
        if h["importancia"] >= 4 and not h.get("tomas"):
            aviso("clave_sin_imagen", h, "hecho clave sin ninguna toma que lo muestre")
        if h["importancia"] >= 4 and not h.get("imagen_coincide", True):
            aviso("clave_imagen_no_coincide", h, "la imagen no muestra lo que dice la narración en un hecho clave")
    orden = sorted(ficha.get("hechos", []), key=lambda h: h["inicio"])
    for a, b in zip(orden, orden[1:]):
        if b["inicio"] < a["fin"] - 1.0:
            aviso("hechos_superpuestos", b, f"los hechos {a['id']} y {b['id']} se pisan", fin=a["fin"])
    return avisos


def resumen_para_guion(ficha: dict, limite: int = 60) -> str:
    """Texto corto para el guionista: personajes, hechos clave, saltos y tramos mudos, con sus segundos."""
    peli = ficha.get("pelicula") or {}
    lineas = [f"Película: {peli.get('titulo_probable') or 'sin título'} — {peli.get('premisa', '')}",
              "Personajes: " + "; ".join(f"{p['nombre']} ({p.get('papel', '')})" for p in ficha.get("personajes", []))]
    claves = [h for h in ficha.get("hechos", []) if h["importancia"] >= 4][:limite]
    lineas += [f"[{h['inicio']:.0f}-{h['fin']:.0f}s] (clave) {h['que_pasa']}" for h in claves]
    if ficha.get("saltos"):
        lineas.append("Saltos de tiempo: " + ", ".join(f"{s['inicio']:.0f}s «{s['frase']}»" for s in ficha["saltos"]))
    if ficha.get("sin_dialogo"):
        lineas.append("Tramos sin diálogo (la imagen cuenta sola): " +
                      ", ".join(f"{m['inicio']:.0f}-{m['fin']:.0f}s" for m in ficha["sin_dialogo"][:20]))
    return "\n".join(lineas)
