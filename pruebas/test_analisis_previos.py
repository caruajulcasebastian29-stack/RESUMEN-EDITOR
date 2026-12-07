"""Importar análisis hechos antes (carpetas «video N»): se reconocen, se arman las filas y no se duplican.

No necesita Ollama: la memoria se reemplaza por una lista en memoria.
Correr con: python -m unittest -v pruebas.test_analisis_previos
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("RESUMEN_EDITOR_DATOS", tempfile.mkdtemp(prefix="previos-datos-"))

from resumen_editor.cerebro import analisis_previos as ap  # noqa: E402

BASE = [{"video": "base-7", "archivo": "Canal · Película de prueba", "duracion": 120.0}]


def carpeta_analisis(raiz: Path, nombre: str, duracion: float, con_ficha: bool = True) -> Path:
    c = raiz / nombre
    c.mkdir(parents=True)
    segs = [{"inicio": float(i * 10), "fin": float(i * 10 + 9), "texto": f"frase número {i} del narrador"}
            for i in range(int(duracion // 10))]
    (c / "transcripcion.json").write_text(json.dumps(segs), encoding="utf-8")
    if con_ficha:
        (c / "ficha.json").write_text(json.dumps({"duracion_s": duracion}), encoding="utf-8")
    (c / "observaciones.md").write_text("# Notas\n- El gancho plantea la premisa en segunda persona.\n- corto\n"
                                        "| tabla | no |\n", encoding="utf-8")
    return c


class MemoriaFalsa:
    def __init__(self):
        self.filas = []

    def borrar_video(self, vid):
        self.filas = [f for f in self.filas if f["video"] != vid]

    def guardar_filas(self, filas, *, reemplazar_video=None, revisar=None):
        revisar()
        self.borrar_video(reemplazar_video)
        self.filas += filas
        return len(filas)


class AnalisisPrevios(unittest.TestCase):
    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp(prefix="analisis-"))
        carpeta_analisis(self.raiz, "video 7", 121.5)
        carpeta_analisis(self.raiz, "video 10", 60.0, con_ficha=False)
        (self.raiz / "mapache-poses").mkdir()  # sin transcripción: no es un análisis

    def test_reconoce_videos_de_fabrica_por_duracion(self):
        nombres = [c.name for c in ap.carpetas(self.raiz)]
        self.assertEqual(nombres, ["video 7", "video 10"])          # orden natural, ignora otras carpetas
        a = ap.leer(self.raiz / "video 7", BASE)
        self.assertTrue(a["de_fabrica"])
        self.assertEqual(a["id"], "base-7")
        b = ap.leer(self.raiz / "video 10", BASE)                   # 60 s: no coincide con ninguno
        self.assertFalse(b["de_fabrica"])
        self.assertEqual(b["id"], "video-10")

    def test_gancho_ventanas_y_notas(self):
        a = ap.leer(self.raiz / "video 7", BASE)
        self.assertIn("frase número 0", a["gancho"])
        self.assertNotIn("frase número 5", a["gancho"])             # 50 s ya no es gancho
        self.assertTrue(all(v["fin"] - v["inicio"] <= ap.VENTANA_S for v in a["ventanas"]))
        self.assertEqual(a["notas"], ["El gancho plantea la premisa en segunda persona."])
        fs = ap.filas(a)
        self.assertEqual(fs[0]["funcion"], "gancho")
        self.assertEqual({f["funcion"] for f in fs}, {"gancho", "narracion_real", "nota"})
        self.assertTrue(all(f["video"] == "previo:" + a["clave_memoria"] for f in fs))
        self.assertTrue(all(set(f) == {"video", "inicio", "funcion", "recurso", "frase", "por_que", "tono"} for f in fs))

    def test_importar_dos_veces_no_duplica(self):
        mem = MemoriaFalsa()
        with patch("resumen_editor.cerebro.memoria.borrar_video", mem.borrar_video), \
             patch("resumen_editor.cerebro.memoria.guardar_filas", mem.guardar_filas), \
             patch("resumen_editor.cerebro.conocimiento.fichas_base", return_value=BASE):
            r1 = ap.importar(self.raiz)
            n = len(mem.filas)
            r2 = ap.importar(self.raiz)
        self.assertEqual(len(r1["videos"]), 2)
        self.assertEqual(r1["filas"], r2["filas"])
        self.assertEqual(len(mem.filas), n)

    def test_dos_analisis_de_la_misma_duracion_conservan_claves_distintas(self):
        otro = carpeta_analisis(self.raiz, "video 8", 121.5)
        a, b = (ap.leer(p, BASE) for p in (self.raiz / "video 7", otro))
        self.assertEqual(a["id"], b["id"])
        self.assertNotEqual(a["clave_memoria"], b["clave_memoria"])

    def test_carpeta_inexistente_o_vacia(self):
        with self.assertRaises(FileNotFoundError):
            ap.carpetas(self.raiz / "no-existe")
        vacia = Path(tempfile.mkdtemp())
        with patch("resumen_editor.cerebro.conocimiento.fichas_base", return_value=BASE):
            with self.assertRaises(ValueError):
                ap.importar(vacia)


if __name__ == "__main__":
    unittest.main()
