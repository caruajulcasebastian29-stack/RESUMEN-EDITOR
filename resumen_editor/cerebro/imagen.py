"""Capa 4 · Imagen: el modelo de visión mira cada toma y dice qué es y qué pasa.

Por toma se saca el fotograma central (y uno más si la toma es larga). Tomas casi idénticas a la
anterior reutilizan su descripción, para no gastar tiempo en lo mismo.

De cada toma queda:
  tipo          pelicula · personaje_del_canal · tarjeta_texto · meme_o_inserto · autopromocion ·
                pantalla_negra · otro
  descripcion   una frase en español
  personajes    quiénes se ven (descripción corta, sin inventar nombres)
  emocion       el tono de la imagen
  texto         lo que esté escrito en pantalla
  superpuesto   cosas pegadas encima de la película (personaje del canal, sticker, logo) y dónde
"""
from __future__ import annotations

import json
import re
import subprocess
from enum import Enum
from pathlib import Path

import numpy as np
from pydantic import BaseModel, Field

from . import ia

ANCHO = 448          # ancho del fotograma que se le pasa al modelo
TOMA_LARGA_S = 4.0   # desde aquí se miran dos fotogramas
PARECIDO = 6         # distancia de huella (0-64) por debajo de la cual dos tomas son «la misma»
TOMA_MINIMA_S = 0.2  # tomas más cortas (destellos, pasos a negro) reusan lo que se vio en la anterior


class Tipo(str, Enum):
    pelicula = "pelicula"
    personaje_del_canal = "personaje_del_canal"
    tarjeta_texto = "tarjeta_texto"
    meme_o_inserto = "meme_o_inserto"
    autopromocion = "autopromocion"
    pantalla_negra = "pantalla_negra"
    otro = "otro"


class Lugar(str, Enum):
    arriba_izquierda = "arriba_izquierda"
    arriba_derecha = "arriba_derecha"
    abajo_izquierda = "abajo_izquierda"
    abajo_derecha = "abajo_derecha"
    centro = "centro"
    pantalla_completa = "pantalla_completa"


class Superpuesto(BaseModel):
    que: str = Field(description="qué es: personaje animado del canal, sticker, logo, flecha, texto…")
    lugar: Lugar


class Toma(BaseModel):
    tipo: Tipo
    descripcion: str = Field(description="una frase en español: qué se ve y qué pasa")
    personajes: list[str] = Field(description="personas o personajes visibles, descritos en pocas palabras")
    emocion: str = Field(description="tono de la imagen en una o dos palabras: tensión, risa, tristeza…")
    texto: str = Field(description="texto escrito en pantalla, vacío si no hay")
    superpuesto: list[Superpuesto] = Field(description="elementos pegados encima de la imagen de la película")


SISTEMA = ("Eres el analista visual de un editor de resúmenes de películas para YouTube. Miras fotogramas "
           "y describes con precisión lo que se ve, sin inventar nombres ni hechos que no estén en la imagen. "
           "Respondes siempre en español.")

PEDIDO = """Fotograma(s) de una toma de un video de resumen de película (segundo {ini:.1f} a {fin:.1f}).

Clasifica la toma:
- pelicula: imagen de la película que se resume
- personaje_del_canal: aparece la mascota o avatar del canal (dibujo o personaje animado que no es de la película)
- tarjeta_texto: pantalla dominada por un texto o rótulo del editor
- meme_o_inserto: fragmento de otra película, serie, meme o video ajeno a la película
- autopromocion: pide suscribirse, anuncia otro canal, redes, patrocinio
- pantalla_negra: negro o casi negro
- otro

Si sobre la imagen de la película hay algo pegado (mascota del canal en una esquina, sticker, logo, flecha),
anótalo en "superpuesto" con su lugar.
Un logo o una marca de agua con el nombre del canal pegado en una esquina NO es «personaje_del_canal»: si el
fondo es la película, el tipo es «pelicula» y el logo va en "superpuesto" como «logo». Solo es
«personaje_del_canal» cuando un dibujo o personaje animado ocupa la imagen o habla a cámara."""


class SinFotograma(Exception):
    """ffmpeg no pudo sacar ninguna imagen de ese momento del video."""


def _fotograma(video: Path, t: float, destino: Path) -> Path:
    """Saca el fotograma del segundo t. Si ahí no hay imagen (pasa con la última toma, cuando dura menos que un
    fotograma y cae después del último cuadro: en el video 6.6 la toma 268 iba de 700,10 a 700,17 s y ffmpeg
    falló tres veces, lo que tiró el estudio entero), prueba un poco antes."""
    if destino.exists():
        return destino
    for atras in (0.0, 0.3, 1.0):
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{max(0.0, t - atras):.3f}", "-i", str(video),
                            "-frames:v", "1", "-vf", f"scale={ANCHO}:-2", "-q:v", "3", str(destino)],
                           capture_output=True)
        if r.returncode == 0 and destino.exists():
            return destino
    raise SinFotograma(f"sin imagen en el segundo {t:.2f}")


def _huella(ruta: Path) -> np.ndarray:
    datos = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(ruta), "-vf", "scale=9:8,format=gray",
                            "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    g = np.frombuffer(datos, np.uint8).reshape(8, 9).astype(int)
    return (g[:, 1:] > g[:, :-1]).reshape(-1)


def analizar(video: Path, carpeta: Path, tomas: list[dict], aviso=None) -> list[dict]:
    destino = carpeta / "imagen.json"
    hechas: list[dict] = json.loads(destino.read_text(encoding="utf-8")) if destino.exists() else []
    # tomas que antes quedaron en blanco (el modelo no respondió): se vuelven a mirar una vez
    en_blanco = [k for k, h in enumerate(hechas) if h.get("sin_describir") and not h.get("reintentada")]
    if len(hechas) >= len(tomas) and not en_blanco:
        return corregir(hechas)
    fotos = carpeta / "fotogramas"
    fotos.mkdir(exist_ok=True)
    anterior = None

    def describir(t: dict):
        nonlocal anterior
        dur = t["fin"] - t["inicio"]
        if dur < TOMA_MINIMA_S and anterior is not None:
            # un destello o un paso a negro de un par de fotogramas: no vale una pregunta al modelo de visión
            return dict(anterior[1], repetida_de=anterior[2])
        try:
            medio = _fotograma(video, t["inicio"] + dur / 2, fotos / f"toma_{t['n']:04d}.jpg")
        except SinFotograma:  # una toma sin imagen no tumba el estudio del video entero
            return dict(ia.vacio(Toma), sin_describir=True, reintentada=True)
        huella = _huella(medio)
        if anterior is not None and int((huella != anterior[0]).sum()) <= PARECIDO:
            return dict(anterior[1], repetida_de=anterior[2])
        imagenes = [medio]
        if dur >= TOMA_LARGA_S:
            try:
                imagenes.insert(0, _fotograma(video, t["inicio"] + dur * 0.2, fotos / f"toma_{t['n']:04d}_a.jpg"))
            except SinFotograma:
                pass
        try:
            r = ia.estructurado(PEDIDO.format(ini=t["inicio"], fin=t["fin"]), Toma, papel="vision",
                                sistema=SISTEMA, imagenes=imagenes, contexto=6144, espera=300)
        except ia.ErrorIA:  # el modelo no pudo con esta toma: se anota en blanco y se sigue con la próxima
            return dict(ia.vacio(Toma), sin_describir=True)
        vista = json.loads(r.model_dump_json())
        anterior = (huella, vista, t["n"])
        return vista

    for k in en_blanco:
        vista = describir(tomas[k])
        hechas[k] = {"n": tomas[k]["n"], **vista, **({"reintentada": True} if vista.get("sin_describir") else {})}
        destino.write_text(json.dumps(hechas, ensure_ascii=False), encoding="utf-8")
        if aviso:
            aviso("Volviendo a mirar las tomas que quedaron en blanco", 100 * len(hechas) / len(tomas))
    anterior = None
    for i in range(len(hechas), len(tomas)):
        hechas.append({"n": tomas[i]["n"], **describir(tomas[i])})
        destino.write_text(json.dumps(hechas, ensure_ascii=False), encoding="utf-8")  # cada toma queda guardada
        if aviso:  # revisa la pausa en cada toma
            aviso("Mirando cada toma", 100 * (i + 1) / len(tomas))
    ia.liberar("vision")
    return corregir(hechas)


MARCA_MINIMA = 0.15      # lo que aparece pegado en 15 de cada 100 tomas o más es una marca de agua, no una mascota
DIBUJO = ("animad", "dibujo", "caricatura", "muñeco", "ilustraci")
# frases que el modelo copia del pedido sin haberlas visto: no prueban que haya un dibujo en la imagen
COPIADO = re.compile(r"(la |una )?mascota (o avatar )?del canal|avatar del canal|dibujo o personaje animado( que no es "
                     r"de la pel[ií]cula)?|posiblemente[^.,;]*", re.IGNORECASE)


def corregir(vistas: list[dict]) -> list[dict]:
    """Arregla el error típico del modelo de visión: confundir la marca de agua del canal (su logo en una
    esquina, presente en casi todas las tomas) con el personaje del canal. En el video 8.8 marcó 286 de 388
    tomas como «personaje_del_canal» por el logo «El Pana Resumen» (que lleva un gatito): eran escenas de la
    película.
    - Lo que aparece pegado en muchas tomas (o se llama logo o marca) es una marca de agua, no una mascota.
    - Si más de 4 de cada 10 tomas salen como personaje del canal, es imposible: solo se quedan así las que
      describen de verdad un dibujo o personaje animado (sin contar las frases copiadas del pedido); las demás
      pasan a «pelicula», y las «mascotas» pegadas pasan a marca de agua.
    - Aunque sean pocas, una toma «personaje_del_canal» cuya descripción no habla de ningún dibujo (sin contar
      las frases copiadas del pedido) es una escena de la película mal clasificada."""
    if not vistas:
        return vistas
    cuenta: dict[str, int] = {}
    for v in vistas:
        for q in {s["que"].strip().lower() for s in v.get("superpuesto", [])}:
            cuenta[q] = cuenta.get(q, 0) + 1
    marcas = {q for q, c in cuenta.items() if c >= MARCA_MINIMA * len(vistas)}
    demasiados = sum(v.get("tipo") == "personaje_del_canal" for v in vistas) > 0.4 * len(vistas)
    salida = []
    for v in vistas:
        v = dict(v)
        sup = []
        for s in v.get("superpuesto", []):
            q = s["que"].strip().lower()
            es_marca = (q in marcas or "logo" in q or "marca" in q
                        or (demasiados and any(p in q for p in ("mascota", "personaje", "avatar"))))
            if es_marca and not q.startswith("marca de agua"):
                s = dict(s, que=f"marca de agua: {s['que']}")
            sup.append(s)
        v["superpuesto"] = sup
        limpia = COPIADO.sub(" ", v.get("descripcion", "")).lower()
        en_esquina = "esquina" in limpia  # un dibujo chico en una esquina es el logo, no un plano del personaje
        es_dibujo = any(p in limpia for p in DIBUJO)
        if v.get("tipo") == "personaje_del_canal" and demasiados and (en_esquina or not es_dibujo):
            v["tipo"], v["corregido"] = "pelicula", "era la marca de agua del canal"
        elif v.get("tipo") == "personaje_del_canal" and not es_dibujo:
            # en el 5.5 marcó 82 tomas así describiendo «un personaje de la película está en una cama…»:
            # si la descripción no habla de ningún dibujo, es una escena de la película
            v["tipo"], v["corregido"] = "pelicula", "no describe ningún dibujo: era una escena de la película"
        salida.append(v)
    return salida


def resumen(vistas: list[dict], tomas: list[dict]) -> dict:
    """Cuánto tiempo ocupa cada tipo de toma y cómo usa el canal sus elementos propios."""
    dur = {t["n"]: t["fin"] - t["inicio"] for t in tomas}
    total = sum(dur.values()) or 1
    por_tipo: dict[str, float] = {}
    for v in vistas:
        por_tipo[v["tipo"]] = por_tipo.get(v["tipo"], 0) + dur.get(v["n"], 0)
    superpuestos = [(v["n"], s) for v in vistas for s in v.get("superpuesto", [])]
    lugares: dict[str, int] = {}
    for _, s in superpuestos:
        lugares[s["lugar"]] = lugares.get(s["lugar"], 0) + 1
    apariciones = [n for n, s in superpuestos if ("personaje" in s["que"].lower() or "mascota" in s["que"].lower())
                   and not s["que"].startswith("marca de agua")]
    # planos completos del personaje del canal: tramos seguidos de tomas de ese tipo
    tipo_n = {v["n"]: v["tipo"] for v in vistas}
    insertos, actual = [], None
    for t in tomas:
        if tipo_n.get(t["n"]) == "personaje_del_canal":
            actual = [t["inicio"], t["fin"]] if actual is None else [actual[0], t["fin"]]
        elif actual is not None:
            insertos.append(actual)
            actual = None
    if actual is not None:
        insertos.append(actual)
    largo = sorted(b - a for a, b in insertos)
    minutos = max((tomas[-1]["fin"] if tomas else 0) / 60, 1e-6)
    return {"insertos_personaje": {"por_minuto": round(len(insertos) / minutos, 2),
                                   "duracion_mediana_s": round(largo[len(largo) // 2], 2) if largo else None},
            "proporcion_por_tipo": {k: round(v / total, 3) for k, v in por_tipo.items()},
            "superpuestos": len(superpuestos), "lugares_superpuestos": lugares,
            "tomas_con_personaje_del_canal": len(apariciones)}
