"""Acabado real por FFmpeg y verificación de medios del proyecto portátil."""
import io
import json
import os
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as XML
from zipfile import ZipFile

from fastapi.testclient import TestClient
from PIL import Image

from pruebas.test_flujo_editor import ffmpeg
from resumen_editor import acabado, archivos, montaje, proyecto


class Acabado(unittest.TestCase):
    def test_graficos_protegidos_y_paquete_con_audio_y_subtitulos(self):
        from resumen_editor.servidor import _exportes, app

        with TemporaryDirectory() as temporal:
            raiz = Path(temporal)
            origen = raiz / "pelicula.mp4"
            voz = raiz / "voz.wav"
            ffmpeg("-f", "lavfi", "-i", "color=c=0x355c75:size=320x180:rate=30:duration=9",
                   "-f", "lavfi", "-i", "sine=frequency=620:duration=9", "-c:v", "libx264", "-c:a", "aac", origen)
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=2.1", voz)
            with (patch.object(proyecto, "PROYECTOS", raiz / "p"), patch.object(proyecto, "AJUSTES", raiz / "ajustes.json"),
                  patch.object(proyecto, "manual", return_value={}), TestClient(app) as cliente):
                p = proyecto.Proyecto.crear(origen)
                proyecto.guardar_ajustes({"tamano": [320, 180]})
                p.escribir("guion.json", {"frases": [
                    {"id": 1, "texto": "Ella es Elena.", "fuente": [0, 3]},
                    {"id": 2, "texto": "Al día siguiente pide ayuda.", "fuente": [3, 6]},
                    {"id": 3, "texto": "Cierra la puerta.", "fuente": [6, 9],
                     "ancla": {"inicio": 7.1, "fin": 7.5, "voz": .8}},
                ]})
                p.escribir("entender/tomas.json", {"tomas": [{"n": n, "inicio": (n-1)*3, "fin": n*3}
                                                           for n in (1, 2, 3)]})
                p.escribir("entender/diagnostico.json", {})
                p.escribir("limpieza.json", {"logo": None, "excluidos": []})
                (p.dir / "voz").mkdir()
                for n in (1, 2, 3):
                    shutil.copyfile(voz, p.dir / f"voz/{n:03d}.wav")
                with patch.object(p, "revisar"):
                    p.montar()
                base = p.dir / "resumen.mp4"
                anterior = archivos.huella(base)
                url = "/api/proyectos/" + p.dir.name
                mapa = {"version": 1, "huella_guion": archivos.huella(p.dir / "guion.json"), "graficos": [
                    dict(id="elena", frase_id=1, tipo="personaje", texto="Elena", inicio=.2, fin=1.5, estado="usar"),
                    dict(id="salto", frase_id=2, tipo="tiempo", texto="Al día siguiente", inicio=.1, fin=1.6, estado="usar"),
                    dict(id="puerta", frase_id=3, tipo="lugar", texto="La casa", inicio=.6, fin=1.4, estado="usar"),
                ]}
                self.assertEqual(cliente.post(url + "/acabado", json=mapa).status_code, 200)

                def exportar(formato, **params):
                    rr = cliente.post(url + "/exportar", data=dict(formato=formato, **params))
                    self.assertEqual(rr.status_code, 200, rr.text)
                    _exportes[p.dir.name]["hilo"].join(timeout=55)
                    self.assertFalse(_exportes[p.dir.name]["hilo"].is_alive())
                    return cliente.get(url + "/exportar").json()

                vista = exportar("vista_grafico", grafico="elena")
                self.assertIsNone(vista.get("error"), vista)
                self.assertIn("taparía", exportar("vista_grafico", grafico="puerta")["error"])
                self.assertIn("requieren revisión", exportar("acabado")["error"])
                mapa["graficos"][2]["estado"] = "omitir"
                self.assertEqual(cliente.post(url + "/acabado", json=mapa).status_code, 200)

                # Simula una salida vigente del PR de mezcla con archivos WAV reales.
                audio = p.dir / "sonido"
                audio.mkdir()
                shutil.copyfile(base, audio / "resumen-con-sonido.mp4")
                duracion = montaje._cuadros(base) / montaje.FPS
                nombres = ["resumen-con-sonido.mp4"]
                for i, pista in enumerate(acabado.PISTAS):
                    archivo = pista + ".wav"
                    ffmpeg("-f", "lavfi", "-i", f"sine=frequency={440 + 90*i}:duration={duracion:.9f}", audio / archivo)
                    nombres.append(archivo)
                p.escribir("sonido/resultado.json", {"huella_video": anterior,
                                                    "archivos": ["sonido/" + x for x in nombres]})
                final = exportar("acabado")
                self.assertIsNone(final.get("error"), final)
                entrega = cliente.get(url + "/acabado").json()["entrega"]
                self.assertEqual(entrega["pistas"], 4)
                self.assertEqual(archivos.huella(base), anterior)
                carpeta = (p.dir / entrega["archivos"][0]).parent
                video_final = carpeta / "resumen-final.mp4"
                self.assertEqual(montaje._cuadros(video_final), montaje._cuadros(base))
                self.assertIn("Cierra la puerta.", (carpeta / "subtitulos.srt").read_text(encoding="utf-8"))
                with ZipFile(carpeta / "linea-de-tiempo.zip") as paquetes:
                    timeline = json.loads(paquetes.read("montaje.otio"))
                    nativo = XML.fromstring(paquetes.read("montaje.kdenlive"))
                    self.assertEqual(nativo.find("profile").get("frame_rate_num"), "30")
                    self.assertEqual(nativo.find("profile").get("width"), "320")
                    for recurso in nativo.findall(".//property[@name='resource']"):
                        if recurso.text != "black":
                            self.assertIn(recurso.text, paquetes.namelist())
                    tracks = timeline["tracks"]["children"]
                    self.assertEqual([t["name"] for t in tracks if t["kind"] == "Audio"],
                                     ["Voz", "Audio original", "Ambiente", "Música"])
                    graficos = tracks[-1]["children"]
                    self.assertEqual(graficos[0]["source_range"]["duration"]["value"], 6)
                    self.assertEqual(graficos[1]["name"], "Elena")
                    for track in tracks:
                        for clip in track["children"]:
                            if clip["OTIO_SCHEMA"] == "Clip.1":
                                self.assertIn(clip["media_reference"]["target_url"], paquetes.namelist())
                    with Image.open(io.BytesIO(paquetes.read("medios/grafico-001.png"))) as capa:
                        minimo, maximo = capa.getchannel("A").getextrema()
                    self.assertEqual(minimo, 0)
                    self.assertGreater(maximo, 100)
                    destino = os.environ.get("RE_ACABADO_PRUEBA_KDENLIVE")
                    if destino:
                        paquetes.extractall(destino)
