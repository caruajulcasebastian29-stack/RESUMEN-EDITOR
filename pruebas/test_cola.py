"""Cola de estudio por carpeta: orden, saltos, fallos, limpieza de audio y que sobreviva a un reinicio.
Correr con: python -m unittest -v pruebas.test_cola
"""
import importlib
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ["RESUMEN_EDITOR_DATOS"] = tempfile.mkdtemp(prefix="cola-datos-")

from resumen_editor.cerebro import cola  # noqa: E402


class Cola(unittest.TestCase):
    def setUp(self):
        cola.FICHAS = Path(tempfile.mkdtemp(prefix="cola-fichas-"))
        cola.ARCHIVO = cola.FICHAS / "_cola.json"
        self.dir = Path(tempfile.mkdtemp(prefix="cola-videos-"))
        for n in ("video 10.10.mp4", "video 2.2.mp4", "video 1.1.mp4", "notas.txt"):
            (self.dir / n).write_bytes(b"x")
        (self.dir / "sub").mkdir()
        (self.dir / "sub" / "otro.mp4").write_bytes(b"x")

    def test_orden_natural_y_sin_duplicar(self):
        r = cola.agregar_carpeta(self.dir)
        self.assertEqual(r["agregados"], ["video 1.1.mp4", "video 2.2.mp4", "video 10.10.mp4"])  # ni txt ni subcarpetas
        r2 = cola.agregar_carpeta(self.dir)
        self.assertEqual(r2["agregados"], [])
        self.assertEqual(r2["pendientes"], 3)
        self.assertEqual(cola.siguiente().name, "video 1.1.mp4")

    def test_salta_lo_ya_estudiado(self):
        f = cola.FICHAS / cola.ident(self.dir / "video 2.2.mp4")
        f.mkdir(parents=True)
        (f / "ficha.json").write_text("{}", encoding="utf-8")
        r = cola.agregar_carpeta(self.dir)
        self.assertEqual(r["saltados"], ["video 2.2.mp4"])

    def test_terminado_fallido_y_reintentar(self):
        cola.agregar_carpeta(self.dir)
        a = cola.siguiente()
        cola.terminado(a)
        b = cola.siguiente()
        cola.fallido(b, "Ollama no responde")
        self.assertEqual(cola.siguiente().name, "video 10.10.mp4")
        e = cola.estado()
        self.assertEqual(e["hechos"], 1)
        self.assertEqual(e["fallidos"], {"video 2.2.mp4": "Ollama no responde"})
        self.assertEqual(cola.reintentar_fallidos(), 1)
        self.assertEqual(cola.estado()["pendientes"], ["video 10.10.mp4", "video 2.2.mp4"])

    def test_video_borrado_pasa_a_fallidos(self):
        cola.agregar_carpeta(self.dir)
        (self.dir / "video 1.1.mp4").unlink()
        self.assertEqual(cola.siguiente().name, "video 2.2.mp4")
        self.assertIn("video 1.1.mp4", cola.estado()["fallidos"])

    def test_limpiar_audio_solo_con_ficha(self):
        v = self.dir / "video 1.1.mp4"
        c = cola.FICHAS / cola.ident(v)
        c.mkdir(parents=True)
        (c / "voz.wav").write_bytes(b"0" * 1000)
        (c / "musica.wav").write_bytes(b"0" * 500)
        self.assertEqual(cola.limpiar_audio(v), 0)            # sin ficha no se toca nada
        self.assertTrue((c / "voz.wav").exists())
        (c / "ficha.json").write_text("{}", encoding="utf-8")
        self.assertEqual(cola.limpiar_audio(v), 1500)
        self.assertFalse((c / "voz.wav").exists())
        self.assertTrue((c / "ficha.json").exists())

    def test_sobrevive_reinicio_y_vaciar(self):
        cola.agregar_carpeta(self.dir)
        fichas, archivo = cola.FICHAS, cola.ARCHIVO
        importlib.reload(cola)
        cola.FICHAS, cola.ARCHIVO = fichas, archivo
        self.assertEqual(len(json.loads(archivo.read_text(encoding="utf-8"))["pendientes"]), 3)
        self.assertEqual(cola.siguiente().name, "video 1.1.mp4")
        cola.vaciar()
        self.assertIsNone(cola.siguiente())

    def test_carpeta_inexistente(self):
        with self.assertRaises(FileNotFoundError):
            cola.agregar_carpeta(self.dir / "no-existe")

    def test_distingue_archivos_homonimos_y_reemplazo(self):
        primero = self.dir / "video 1.1.mp4"
        homonimo = self.dir / "sub" / primero.name
        homonimo.write_bytes(b"otro")
        inicio = cola.ident(primero)
        self.assertNotEqual(inicio, cola.ident(homonimo))
        primero.write_bytes(b"reemplazado")
        self.assertNotEqual(inicio, cola.ident(primero))


if __name__ == "__main__":
    unittest.main()
