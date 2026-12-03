"""Hallazgos con tiempos que el usuario puede incorporar al manual."""
import re

from ..archivos import guardar_json

FOCOS = {"todo", "gancho", "ritmo", "avatar", "narracion"}


def proponer(carpeta, foco, tomas, vistas, narracion, duracion):
    propuestas = []

    def agregar(tipo, inicio, fin, evidencia, tecnica):
        if foco == "todo" or foco == tipo:
            propuestas.append({"id": len(propuestas) + 1, "tipo": tipo, "inicio": inicio, "fin": fin,
                               "evidencia": evidencia, "tecnica": tecnica, "estado": "pendiente"})

    gancho = narracion.get("gancho") or {}
    if gancho.get("frase") and not gancho.get("sin_respuesta"):
        fin = min(max(0.0, gancho.get("segundos_hasta_la_historia") or 30.0), duracion)
        agregar("gancho", 0.0, fin, gancho["frase"],
                "Abrir con una pregunta o una anticipación respaldada por un plano y marcar dónde se responde.")
    momentos = [m for v in narracion.get("ventanas", []) for m in v.get("momentos", [])
                if m.get("frase") and isinstance(m.get("inicio"), (int, float))]
    for m in momentos[:4]:
        agregar("narracion", m["inicio"], m.get("fin", m["inicio"]), m["frase"],
                "Usar una pausa o un cambio de energía con intención y regresar a la acción que se está narrando.")
    por_n = {t["n"]: t for t in tomas}
    for v in vistas:
        t = por_n.get(v["n"])
        if not t:
            continue
        if v.get("tipo") == "personaje_del_canal":
            agregar("avatar", t["inicio"], t["fin"], v.get("descripcion", "Plano propio del avatar"),
                    "Reservar un plano propio para un remate fuerte y volver enseguida al punto exacto de la acción.")
            break
    for v in vistas:
        t = por_n.get(v["n"])
        figura = next((s for s in v.get("superpuesto", []) if re.search("avatar|mascota|personaje", s["que"], re.I)), None)
        if figura and t:
            agregar("avatar", t["inicio"], t["fin"], f"{figura['que']} · {figura.get('lugar', '')}",
                    "Usar una esquina despejada para una reacción breve, con caras y subtítulos visibles.")
            break
    if len(tomas) >= 2:
        largo = sorted(t["fin"] - t["inicio"] for t in tomas)
        mediana = largo[len(largo) // 2]
        ejemplo = min(tomas, key=lambda t: abs(t["fin"] - t["inicio"] - mediana))
        agregar("ritmo", ejemplo["inicio"], ejemplo["fin"], f"Duración típica medida: {mediana:.2f} s por plano.",
                f"Tomar {mediana:.2f} s como referencia flexible y dejar pausas cuando la escena necesite respirar.")
    guardar_json(carpeta / "propuestas.json", propuestas)
