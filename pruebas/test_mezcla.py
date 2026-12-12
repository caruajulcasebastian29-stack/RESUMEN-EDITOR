"""Prueba el montaje, los sonidos seleccionados y la mezcla con FFmpeg."""
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

from pruebas.test_flujo_editor import ffmpeg
from resumen_editor import archivos, mezcla, proyecto


class Mezcla(unittest.TestCase):
    def test_dialogo_pausa_y_momento_original_con_cuatro_pistas(self):
        from resumen_editor.servidor import _p, app, _exportes

        with TemporaryDirectory() as carpeta:
            base = Path(carpeta)
            video, fondo = base / "pelicula.mp4", base / "fondo.wav"
            aire = base / "ambiente.wav"
            ffmpeg("-f", "lavfi", "-i", "testsrc2=duration=6:size=160x90:rate=30", "-f", "lavfi",
                   "-i", "sine=frequency=330:duration=6", "-pix_fmt", "yuv420p", video)
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=880:duration=1.5:sample_rate=44100", fondo)
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=990:duration=5:sample_rate=44100", aire)
            with (patch.object(proyecto, "PROYECTOS", base / "p"), patch.object(proyecto, "AJUSTES", base / "ajustes.json"),
                  patch.object(proyecto, "manual", return_value={}), TestClient(app) as cliente):
                p = proyecto.Proyecto.crear(video)
                p.escribir("guion.json", {"frases": [{"id": 1, "texto": "Mira la puerta.", "fuente": [0, 4],
                                                     "fuentes": [[0, 4]]}]})
                p.escribir("entender/tomas.json", {"tomas": [{"n": 1, "inicio": 0, "fin": 4}]})
                p.escribir("entender/diagnostico.json", {})
                p.escribir("limpieza.json", {"logo": None, "excluidos": []})
                proyecto.guardar_ajustes({"tamano": [160, 90]})
                (p.dir / "voz").mkdir()
                ffmpeg("-f", "lavfi", "-i", "sine=frequency=660:duration=1.4:sample_rate=44100",
                       "-af", "apad=whole_dur=4", p.dir / "voz/001.wav")
                with patch.object(p, "revisar"):
                    p.montar()
                self.assertIsNone(mezcla._pista_original(p))
                ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=6", p.dir / "fondo.wav")
                original = archivos.huella(p.dir / "resumen.mp4")
                ruta = "/api/proyectos/" + p.dir.name
                huella = cliente.get(ruta + "/sonido").json()["huella"]
                plan = {"version": 1, "huella": huella, "eventos": [
                    {"id": "golpe", "pista": "original", "inicio": 1.7, "fin": 2.3, "estado": "usar"},
                    {"id": "tension", "pista": "pausa", "inicio": 2.8, "fin": 3.3, "estado": "usar"},
                    {"id": "fuera", "pista": "original", "inicio": 4.5, "fin": 5, "estado": "usar"},
                    {"id": "voz-ocupada", "pista": "original", "inicio": .45, "fin": 1, "estado": "usar"},
                    {"id": "sugerencia", "pista": "original", "inicio": 3.4, "fin": 3.8, "estado": "por_confirmar"},
                ]}
                invalido = cliente.post(ruta + "/sonido/mapa", json=dict(plan, huella="otra película"))
                self.assertEqual(invalido.status_code, 422)
                self.assertEqual(cliente.post(ruta + "/sonido/mapa", json=plan).status_code, 200)
                for pista, recurso in (("musica", fondo), ("ambiente", aire)):
                    with recurso.open("rb") as audio:
                        r = cliente.post(ruta + "/sonido/pistas/" + pista, files={"audio": (f"{pista}.wav", audio)})
                    self.assertEqual(r.status_code, 200, r.text)
                r = cliente.post(ruta + "/exportar", data={"formato": "sonido"})
                self.assertEqual(r.status_code, 200, r.text)
                _exportes[p.dir.name]["hilo"].join(45)
                self.assertFalse(_exportes[p.dir.name]["hilo"].is_alive())
                reporte = cliente.get(ruta + "/exportar").json()
                self.assertIsNone(reporte.get("error"), reporte)
                estado = cliente.get(ruta + "/sonido").json()
                self.assertTrue(estado["vigente"])
                resultado = estado["resultado"]
                pistas = [p.dir / f for f in resultado["archivos"]]
                self.assertEqual(len(pistas), 5)
                self.assertAlmostEqual(resultado["niveles"]["lufs"], -14, delta=1)
                self.assertLessEqual(resultado["niveles"]["pico_dbtp"], -.9)
                self.assertIn("narración ocupa", resultado["momentos"][3]["aviso"])
                self.assertAlmostEqual(resultado["momentos"][0]["inicio"], 1.7)
                self.assertIn("no contiene", resultado["momentos"][2]["aviso"])
                self.assertIn("Por confirmar", resultado["momentos"][4]["aviso"])
                self.assertEqual(archivos.huella(p.dir / "resumen.mp4"), original)
                self.assertEqual(_p(p.dir.name).leer("sonido/resultado.json")["archivos"], resultado["archivos"])

                def pico(path, a, b):
                    with wave.open(str(path), "rb") as wav:
                        wav.setpos(round(a * mezcla.TASA))
                        x = np.frombuffer(wav.readframes(round((b - a) * mezcla.TASA)), dtype="<i2")
                    return np.max(np.abs(x.astype(float)))

                _, voz, original_pista, ambiente, musica = pistas
                self.assertGreater(pico(voz, .3, 1), 600)
                self.assertEqual(pico(original_pista, .3, 1), 0)
                self.assertGreater(pico(original_pista, 1.8, 2.2), 300)
                self.assertEqual(pico(original_pista, 3.5, 3.7), 0)
                self.assertEqual(pico(ambiente, 2.9, 3.2), 0)
                self.assertEqual(pico(musica, 2.9, 3.2), 0)
                self.assertGreater(pico(musica, 3.5, 3.8), 100)
                mezcla_pcm = base / "mezcla.wav"
                ffmpeg("-i", pistas[0], "-map", "0:a:0", "-ac", 1, mezcla_pcm)

                def energia(a, b, hz):
                    with wave.open(str(mezcla_pcm), "rb") as wav:
                        wav.setpos(round(a * mezcla.TASA))
                        x = np.frombuffer(wav.readframes(round((b - a) * mezcla.TASA)), dtype="<i2")
                    angulo = 2 * np.pi * hz * np.arange(len(x)) / mezcla.TASA
                    return abs(np.mean(x * np.exp(-1j * angulo)))

                self.assertGreater(energia(.4, 1.2, 660), 700)
                self.assertGreater(energia(2.31, 2.55, 880), energia(.85, 1.2, 880) * 1.5)
                self.assertLess(energia(2.9, 3.2, 880), 10)
                self.assertGreater(energia(1.8, 2.2, 440), 120)
                self.assertLess(energia(1.8, 2.2, 330), 20)
                (p.dir / "fondo.wav").unlink()
                self.assertFalse(cliente.get(ruta + "/sonido").json()["vigente"])

    def test_sonido_se_mueve_al_recomponer_y_no_salta_a_otra_escena(self):
        plan = {"eventos": [
            dict(id="golpe", pista="original", inicio=5, fin=5.5, estado="usar"),
            dict(id="cancion", pista="original", inicio=9, fin=10, estado="usar"),
        ]}
        primera, _ = mezcla._ubicar(plan, [(4, 6, 2, 1)])
        segunda, avisos = mezcla._ubicar(plan, [(4, 6, 4, 1)])
        self.assertEqual(primera[0]["salida"] / mezcla.TASA, 3)
        self.assertEqual(segunda[0]["salida"] / mezcla.TASA, 5)
        self.assertEqual(len(segunda), 1)
        self.assertIn("no contiene", avisos[1]["aviso"])

    def test_conserva_inicio_y_desambigua_cuando_aparece_dos_veces(self):
        plan = {"eventos": [dict(id="golpe", pista="original", inicio=5, fin=6.9, estado="usar")]}
        tramos = [(4, 5.6, 0, 1), (4, 5.6, 4, 9)]
        eventos, avisos = mezcla._ubicar(plan, tramos)
        self.assertFalse(eventos)
        self.assertIn("varios cortes", avisos[0]["aviso"])
        plan["eventos"][0]["frase_id"] = 9
        eventos, avisos = mezcla._ubicar(plan, tramos)
        self.assertEqual(eventos[0]["salida"] / mezcla.TASA, 5)
        self.assertAlmostEqual(eventos[0]["termina"] / mezcla.TASA, 5.6)
        self.assertIn("recorta", avisos[0]["aviso"])
