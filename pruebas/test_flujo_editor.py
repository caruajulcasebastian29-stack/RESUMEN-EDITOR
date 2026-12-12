"""Regresiones del editor y piloto reproducible con archivos reales generados por FFmpeg."""
import json
import os
import shutil
import subprocess
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from fastapi.testclient import TestClient

from resumen_editor import animacion, archivos, fish, laboratorio, montaje, proyecto
from resumen_editor.cerebro.cortes import Elector
from resumen_editor.cerebro import modelos
from resumen_editor.guion import interpretar


def ffmpeg(*args):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr)


class Editor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporal = TemporaryDirectory(prefix="editor-pruebas-")
        cls.addClassCleanup(cls.temporal.cleanup)
        cls.raiz = Path(cls.temporal.name)
        cls.video = cls.raiz / "resumen.mp4"
        cls.voz = cls.raiz / "voz.wav"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=160x90:rate=30:duration=6",
               "-f", "lavfi", "-i", "sine=frequency=500:duration=6", "-c:v", "libx264", "-pix_fmt", "yuv420p",
               "-c:a", "aac", cls.video)
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=660:duration=2", cls.voz)

    def setUp(self):
        carpeta = self.raiz / str(len(list(self.raiz.iterdir())))
        carpeta.mkdir()
        self.dir = carpeta
        for name, value in {"PROYECTOS": carpeta / "p", "DATOS": carpeta, "AJUSTES": carpeta / "ajustes.json"}.items():
            active = patch.object(proyecto, name, value)
            active.start()
            self.addCleanup(active.stop)

    def test_fish_dos_ritmos_mismo_guion_y_revision_independiente(self):
        from resumen_editor.servidor import app

        p = proyecto.Proyecto.crear(self.video)
        p.escribir("guion.json", {"frases": [
            {"id": 1, "texto": "Hola [pausa]", "fuente": [0, 3], "fuentes": [[0, 3]]},
            {"id": 2, "texto": "Adiós", "fuente": [3, 6], "fuentes": [[3, 6]]},
        ]})
        p.escribir("entender/tomas.json", {"tomas": [
            {"n": 1, "inicio": 0, "fin": 3}, {"n": 2, "inicio": 3, "fin": 6},
        ]})
        p.escribir("entender/diagnostico.json", {})
        p.escribir("limpieza.json", {"logo": None, "excluidos": []})
        proyecto.guardar_ajustes({"tamano": [160, 90]})
        shutil.copyfile(self.video, p.dir / "resumen.mp4")
        p.guardar_estado(paso="lotes")
        p.escribir("lotes.json", [{"n": 1, "estado": "ok", "frases": [1, 2]}])
        huella_original = archivos.huella(p.dir / "resumen.mp4")
        api = f"/api/proyectos/{p.dir.name}"
        montar_fish = fish.montar

        def alineador(wav, frases, *, revisar, aviso):
            revisar()
            self.assertEqual([f["hablado"] for f in frases], ["Hola", "Adiós"])
            if frases[1]["ancla"]:
                self.assertEqual(frases[1]["dur_provisional"], 2)
            with wave.open(str(wav), "rb") as grabacion:
                dur = grabacion.getnframes() / grabacion.getframerate()
            inicio = 0.85 if dur < 2.3 else 1.85
            if dur > 3:
                return [{"id": 1, "estado": "faltante"}]
            return [
                {"id": 1, "estado": "alineada", "inicio": 0.03, "fin": inicio - 0.1, "limites": [inicio - 0.1]},
                {"id": 2, "estado": "dudosa" if dur > 2.3 else "alineada", "inicio": inicio,
                 "fin": dur - 0.1, "limites": [dur - 0.1], "ancla_sugerida": 1.25, "motivo": "Pausa corta" if dur > 2.3 else ""},
            ]

        def montar_con_medicion(p, e, aviso):
            montar_fish(p, e, aviso, alinear=alineador)

        def grabar(cliente, firma, dur, extension="wav"):
            ruta = self.dir / f"fish.{extension}"
            ffmpeg("-f", "lavfi", "-i", f"sine=frequency=660:duration={dur}", ruta)
            with ruta.open("rb") as archivo:
                r = cliente.post(api + "/fish", files={"audio": (ruta.name, archivo, "application/octet-stream")},
                                 data={"guion": firma})
            self.assertEqual(r.status_code, 200, r.text)
            from resumen_editor.servidor import _p
            _p(p.dir.name)._hilo.join(timeout=35)
            d = cliente.get(api).json()
            self.assertFalse(d["trabajando"])
            return d["fish"]

        with (TestClient(app) as cliente, patch.object(fish, "montar", side_effect=montar_con_medicion),
              patch.object(proyecto, "manual", return_value={}), patch.object(proyecto.Proyecto, "revisar"),
              patch.object(proyecto.lotes, "aprender")):
            guion = cliente.get(api + "/fish/guion").json()
            self.assertEqual(guion["texto"], "Hola\n\nAdiós")
            primera = grabar(cliente, guion["guion"], 2)
            self.assertEqual(primera["estado"], "lista", primera)
            editar = api + "/fish/lotes/1"
            self.assertEqual(cliente.post(editar, data={"edicion": primera["lista"], "ok": True}).status_code, 200)
            primero = proyecto.Proyecto(p.dir / primera["edicion"])
            self.assertEqual(primero.leer("voz/001.json")["cuadros"], 24)
            segunda = grabar(cliente, guion["guion"], 2.8)
            self.assertEqual(segunda["estado"], "lista", segunda)
            segundo = proyecto.Proyecto(p.dir / segunda["edicion"])
            self.assertEqual(segundo.leer("voz/001.json")["cuadros"], 54)
            archivos.verificar_av(segundo.dir / "resumen.mp4", 2.8)
            self.assertEqual(segunda["lotes"][0]["estado"], "pendiente")
            self.assertIn("Frase 2 · Pausa corta", segunda["lotes"][0]["avisos"])
            self.assertEqual(cliente.post(editar, data={"edicion": primera["lista"], "ok": True}).status_code, 409)
            self.assertEqual(cliente.get(api + "/archivo/" + segunda["edicion"] + "/resumen.mp4").status_code, 200)
            fallo = grabar(cliente, guion["guion"], 3.3)
            self.assertIn("Frase 1 · falta", fallo["mensaje"])
            self.assertEqual(fallo["lista"], segunda["lista"])
            self.assertEqual(p.leer("lotes.json")[0]["estado"], "ok")
            self.assertEqual(archivos.huella(p.dir / "resumen.mp4"), huella_original)
            self.assertEqual(cliente.post(api + "/fish/cancelar").status_code, 200)
            self.assertIsNone(cliente.get(api).json()["fish"]["pendiente"])
            original = p.leer("guion.json")
            original["frases"][1].update(texto="[groseria: Adiós]",
                                          ancla={"inicio": 3.5, "fin": 3.7, "voz": 0.3})
            p.escribir("guion.json", original)
            provisional = p.dir / "voz/002.wav"
            provisional.parent.mkdir()
            shutil.copyfile(self.voz, provisional)
            p.escribir("trabajo/frase_002.json", {"dur_voz": 2, "firma": {
                "voz": archivos.huella(provisional), "ancla": original["frases"][1]["ancla"]}})
            nuevo = cliente.get(api + "/fish/guion").json()
            pendiente = grabar(cliente, nuevo["guion"], 2, "mp3")
            self.assertEqual(pendiente["estado"], "confirmar", pendiente)
            self.assertEqual(pendiente["marcas"][0]["id"], 2)
            self.assertEqual(pendiente["marcas"][0]["sugerida"], 1.25)
            url = api + "/fish/marcas/" + pendiente["pendiente"]
            rechazado = cliente.post(url, json={"2": {"ancla": .2}})
            self.assertEqual(rechazado.status_code, 422, rechazado.text)
            listo = cliente.post(url, json={"2": {"ancla": 1.2, "censura": [1.45, 1.62]}})
            self.assertEqual(listo.status_code, 200, listo.text)
            from resumen_editor.servidor import _p
            _p(p.dir.name)._hilo.join(timeout=35)
            estado = cliente.get(api).json()["fish"]
            self.assertEqual(estado["estado"], "lista", estado)
            final = proyecto.Proyecto(p.dir / estado["edicion"])
            self.assertEqual(final.leer("voz/002.json")["censura"], [1.45 - .8, 1.62 - .8])
            self.assertEqual(archivos.huella(p.dir / "resumen.mp4"), huella_original)

    def test_la_aprobacion_se_pierde_al_cambiar_el_empalme_del_lote(self):
        p = proyecto.Proyecto.crear(self.video)
        partes = [self.dir / f"{n}.mp4" for n in range(3)]
        for pieza in partes:
            shutil.copyfile(self.video, pieza)
        frases = [interpretar(n, "Prueba", (0, 6), False)[0] for n in range(3)]
        with (patch.object(proyecto.lotes, "partir", return_value=[[0], [1, 2]]),
              patch.object(montaje, "unir")):
            p.preparar_lotes(partes, frases)
            lotes = p.leer("lotes.json")
            lotes[0].update(estado="ok", comentario="Vi el empalme")
            p.escribir("lotes.json", lotes)
            p.preparar_lotes(partes, frases)
            self.assertEqual(p.leer("lotes.json")[0]["estado"], "ok")
            with partes[1].open("ab") as pieza:
                pieza.write(b"contenido distinto")
            p.preparar_lotes(partes, frases)
            self.assertEqual(p.leer("lotes.json")[0]["estado"], "pendiente")

    def test_fish_recorta_sobrante_separado_de_palabras(self):
        p = proyecto.Proyecto.crear(self.video)
        p.escribir("guion-provisional.json", {"frases": [
            {"id": 1, "texto": "Uno", "fuente": [0, 3]},
            {"id": 2, "texto": "Dos", "fuente": [3, 6]},
        ]})
        ruta = self.dir / "tres-tonos.wav"
        with wave.open(str(ruta), "wb") as wav:
            wav.setparams((1, 2, 44100, 0, "NONE", "not compressed"))
            for muestra in (111, 555, 222):
                wav.writeframes(muestra.to_bytes(2, "little") * 44100)
        fish._preparar_voz(p, ruta, [
            {"id": 1, "inicio": 0, "fin": 1, "corte_despues": 1, "extras": [[1, 2]], "limites": []},
            {"id": 2, "inicio": 2, "fin": 3, "corte_antes": 2, "limites": []},
        ], lambda: None)
        for n, amplitud in [(1, 111), (2, 222)]:
            with wave.open(str(p.dir / f"voz/{n:03d}.wav"), "rb") as wav:
                self.assertEqual(wav.getnframes(), 44100)
                self.assertEqual(wav.readframes(44100), amplitud.to_bytes(2, "little") * 44100)

    def test_una_aprobacion_antigua_se_conserva_con_lotes_identicos(self):
        p = proyecto.Proyecto.crear(self.video)
        (p.dir / "trabajo").mkdir()
        frases = [interpretar(1, "Prueba", (0, 6), False)[0]]
        p.preparar_lotes([self.video], frases)
        lotes = p.leer("lotes.json")
        lotes[0].pop("firma")
        lotes[0].update(estado="ok", comentario="Ya revisé este clip")
        p.escribir("lotes.json", lotes)
        p.preparar_lotes([self.video], frases)
        self.assertEqual(p.leer("lotes.json")[0]["estado"], "ok")

    def test_censura_fish_silencia_solo_el_intervalo_marcado(self):
        voz = self.dir / "grabacion.wav"
        sonido_corte = self.dir / "efecto.wav"
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=660:duration=2:sample_rate=44100", voz)
        ffmpeg("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.1", sonido_corte)
        frase = interpretar(1, "Hola [groseria: palabra]", (0, 4), False)[0]
        with patch.object(montaje.recursos, "sonido_corte", return_value=sonido_corte):
            salida = montaje._audio_frase(frase, voz, 88200, self.dir, None, [],
                                          voz_final={"censura": [0.5, 0.8]})
        with wave.open(str(salida), "rb") as wav:
            wav.setpos(22050)
            self.assertEqual(set(wav.readframes(13230)), {0})
            self.assertTrue(any(wav.readframes(500)))

    def test_vista_de_corte_aplica_solo_la_frase_y_conserva_sonido_sincronizado(self):
        from resumen_editor.servidor import _p, app

        p = proyecto.Proyecto.crear(self.video)
        p.escribir("guion.json", {"frases": [
            {"id": n, "texto": texto, "fuente": [0, 6], "fuentes": [[0, 6]]}
            for n, texto in enumerate(("Abre la puerta.", "Espera el golpe.", "Mira su reacción.", "Sale."), 1)
        ]})
        p.escribir("entender/tomas.json", {"tomas": [{"n": 1, "inicio": 0, "fin": 6}]})
        p.escribir("entender/diagnostico.json", {})
        p.escribir("limpieza.json", {"logo": None, "excluidos": []})
        proyecto.guardar_ajustes({"tamano": [160, 90]})
        (p.dir / "voz").mkdir()
        for n in range(1, 5):
            shutil.copyfile(self.voz, p.dir / f"voz/{n:03d}.wav")
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=6", p.dir / "fondo.wav")
        r = f"/api/proyectos/{p.dir.name}"
        with (TestClient(app) as cliente, patch.object(proyecto, "manual", return_value={}),
              patch.object(proyecto.Proyecto, "revisar"),
              patch.object(proyecto.lotes, "partir", return_value=[[0], [1], [2], [3]])):
            p.montar()
            lotes = p.leer("lotes.json")
            for lote in lotes:
                lote["estado"] = "ok"
            p.escribir("lotes.json", lotes)
            video = p.dir / "resumen.mp4"
            anterior = archivos.huella(video)
            duracion_anterior = p.leer("trabajo/frase_002.json")["dur"]
            piezas = [archivos.huella(p.dir / f"trabajo/frase_{n:03d}.mp4") for n in range(1, 5)]
            p.escribir("entender/cortes-propuestos.json", {
                "version": 1, "huella_guion": archivos.huella(p.dir / "guion.json"),
                "propuestas": [{"frase_id": 2, "inicio": 1, "fin": 3.3, "motivo": "Se ve la puerta."}],
            })
            self.assertEqual(cliente.get(r + "/cortes").json()["propuestas"][0]["frase_id"], 2)
            with (p.dir / "fondo.wav").open("rb") as fuente:
                subida = cliente.post(r + "/cortes/audio", files={"audio": ("limpio.wav", fuente)})
            self.assertEqual(subida.status_code, 200, subida.text)
            rr = cliente.post(r + "/cortes/2/vista", json={"toma": [1, 3.3], "pausa": [3.4, 4.0667]})
            self.assertEqual(rr.status_code, 200, rr.text)
            _p(p.dir.name)._hilo.join(timeout=35)
            vista = cliente.get(r + "/cortes").json()["vista"]
            self.assertEqual(vista["estado"], "lista", vista)
            self.assertEqual(archivos.huella(video), anterior)
            self.assertEqual(cliente.get(r + "/archivo/" + vista["video"]).status_code, 200)
            meta = json.loads((p.dir / vista["video"]).with_suffix(".json").read_text(encoding="utf-8"))
            self.assertEqual(meta["pausa_original"]["fuente"][0], 3.4)
            self.assertAlmostEqual(meta["pausa_original"]["salida"], duracion_anterior)
            self.assertAlmostEqual(meta["dur"], duracion_anterior + 20 / 30)
            with wave.open(str(p.dir / vista["video"]).replace("frase_", "audio_").replace(".mp4", ".wav"), "rb") as audio:
                self.assertEqual(audio.getnframes(), round(meta["dur"] * 44100))
                audio.setpos(round((duracion_anterior + .1) * 44100))
                self.assertTrue(any(audio.readframes(4410)))
            rr = cliente.post(r + "/cortes/2/aplicar", json={"revision": vista["revision"]})
            self.assertEqual(rr.status_code, 200, rr.text)
            _p(p.dir.name)._hilo.join(timeout=50)
            aplicada = cliente.get(r + "/cortes").json()["vista"]
            self.assertEqual(aplicada["estado"], "aplicada", aplicada)
            self.assertNotEqual(archivos.huella(video), anterior)
            actuales = [archivos.huella(p.dir / f"trabajo/frase_{n:03d}.mp4") for n in range(1, 5)]
            self.assertEqual(piezas[:1] + piezas[2:], actuales[:1] + actuales[2:])
            self.assertEqual([l["estado"] for l in p.leer("lotes.json")],
                             ["pendiente", "pendiente", "pendiente", "ok"])

    def test_ajuste_rechaza_toma_que_pierde_la_accion_y_pausa_sin_pista_limpia(self):
        from resumen_editor import ajuste_cortes
        frase = interpretar(1, "Abre la puerta.", (0, 6), False)[0]
        frase.ancla = {"inicio": 2, "fin": 2.2, "voz": .5}
        with self.assertRaisesRegex(ValueError, "momento imprescindible"):
            ajuste_cortes.resolver(frase, {"toma": [2.2, 5]}, 2, [], None, 30)
        with self.assertRaisesRegex(ValueError, "pista limpia"):
            ajuste_cortes.resolver(frase, {"toma": [1, 4], "pausa": [4, 5]}, 2, [], None, 30)

    def test_pausa_labs_usa_los_segundos_de_la_pelicula(self):
        from resumen_editor import ajuste_cortes
        clips = [{"inicio": 0, "fin": 6, "pelicula": [120, 126]},
                 {"inicio": 6, "fin": 8, "pelicula": [126, 128]}]
        self.assertEqual(ajuste_cortes.segundo_audio(5, 7, clips), 125)
        clips[1]["pelicula"] = [800, 802]
        with self.assertRaisesRegex(ValueError, "empalme"):
            ajuste_cortes.segundo_audio(5, 7, clips)
        clips[1]["congelado"] = True
        with self.assertRaisesRegex(ValueError, "empalme"):
            ajuste_cortes.segundo_audio(6, 7, clips)

    def test_frase_larga_protege_el_cuadro_de_la_accion_en_una_toma_corta(self):
        fuente = self.dir / "tres-tomas.mp4"
        voz = self.dir / "frase.wav"
        ffmpeg("-f", "lavfi", "-i", "color=blue:size=160x90:rate=30:duration=4.5",
               "-vf", ("drawbox=c=red:t=fill:enable='between(n,45,89)',"
                       "drawbox=c=yellow:t=fill:enable='between(n,60,74)',"
                       "drawbox=c=green:t=fill:enable='gte(n,90)'"), fuente)
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=740:duration=3.5", voz)
        tomas = [{"n": n + 1, "inicio": n * 1.5, "fin": (n + 1) * 1.5} for n in range(3)]
        f, _ = interpretar(1, "Ana abre la puerta.", (0, 4.5), False)
        f.ancla = {"inicio": 2.0, "fin": 2.5, "voz": 1.2}
        elector = Elector(tomas, [], {}, {})
        salida = montaje.montar_frase(f, voz, fuente, [], [], None, (160, 90), self.dir / "automatica",
                                      elector=elector)
        manual = montaje.montar_frase(f, voz, fuente, [], [], None, (160, 90), self.dir / "ajustada",
                                      elector=Elector(tomas, [], {}, {}),
                                      ajuste={"toma": [1.5, 3.0]})
        for video in (salida, manual):
            colores = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(video), "-map", "0:v:0",
                                               "-vf", "crop=2:2:60:40", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
            def amarillo(n):
                r, g, b = colores[n * 12:n * 12 + 3]
                return r > 200 and g > 200 and b < 40
            self.assertFalse(amarillo(35))
            self.assertTrue(all(amarillo(n) for n in range(36, 51)))
            self.assertFalse(amarillo(51))
        self.assertEqual(elector.usadas, {1, 2, 3})
        sin_inicio = Elector(tomas, [], {}, {})
        with self.assertRaisesRegex(ValueError, "Falta imagen comprobada"):
            sin_inicio.elegir([(1.5, 4.5)], f.hablado, 3.5, ancla=f.ancla)
        self.assertEqual(sin_inicio.usadas, set())

    def test_nombres_repetidos_y_originales(self):
        a, b = proyecto.Proyecto.crear(self.video), proyecto.Proyecto.crear(self.video)
        self.assertNotEqual(a.dir, b.dir)
        self.assertEqual(a.estado()["titulo"], b.estado()["titulo"])
        self.assertEqual(archivos.huella(a.origen), archivos.huella(self.video))

    def test_limites_y_exclusion(self):
        tomas = [{"n": 1, "inicio": 0, "fin": 2}, {"n": 2, "inicio": 2, "fin": 4}]
        e = Elector(tomas, [], {}, {}, excluidos=[{"inicio": 1, "fin": 2}])
        self.assertEqual(e.elegir([(0, 2)], "prueba", 1), [(0, 1)])
        with self.assertRaisesRegex(ValueError, "Faltan"):
            e.elegir([(0, 2)], "prueba", 1.1)
        with self.assertRaisesRegex(ValueError, "Faltan"):
            e.elegir([(2, 4)], "prueba", 4)

    def test_modelo_vacio_se_repara(self):
        cache = self.dir / "modelos"
        (cache / "silero_vad.onnx").mkdir(parents=True)

        def descargar(url, destino, progreso):
            Path(destino).write_bytes(b"a" * 2048)

        with patch.object(modelos, "CARPETA", cache), patch.object(modelos.urllib.request, "urlretrieve", descargar):
            self.assertTrue(modelos.ruta("vad").is_file())

    def test_retomar_voz_danada(self):
        p = proyecto.Proyecto.crear(self.video)
        p.escribir("guion.json", {"frases": [{"id": 1, "texto": "Prueba", "fuente": [0, 3]}]})
        wav = p.dir / "voz" / "001.wav"
        wav.parent.mkdir()
        wav.touch()

        class Motor:
            def generar(self, frase, destino):
                shutil.copy2(Editor.voz, destino)

        with patch.object(p, "_motor_voz", return_value=Motor()) as cargar:
            p.generar_voz()
            proyecto.Proyecto(p.dir).leer("voz/001.json")
            p.generar_voz()
            self.assertEqual(cargar.call_count, 1)
            wav.write_bytes(b"roto")
            p.generar_voz()
            self.assertEqual(cargar.call_count, 2)
        self.assertGreater(wav.stat().st_size, 44)

    def test_importar_labs(self):
        p = proyecto.Proyecto.crear(self.video)
        mapa = self.dir / "mapa.json"
        archivos.guardar_json(mapa, self.plan())
        guion = self.dir / "guion.txt"
        guion.write_text("Una frase.", encoding="utf-8")
        voz = self.dir / "locucion.wav"
        ffmpeg("-i", self.video, "-map", "0:a:0", "-c:a", "pcm_s16le", voz)
        laboratorio.importar(p, mapa, voz, guion)
        self.assertEqual(p.estado()["paso"], "auditoria")
        self.assertEqual(p.leer("entender/mapa.json")["hechos"][0]["que_pasa"], "Una frase.")
        self.assertEqual([s["codec_type"] for s in archivos.medios(p.dir / "cortes-mudos.mp4")["streams"]], ["video"])
        self.assertEqual(archivos.huella(p.origen), archivos.huella(self.video))
        incorrecto = self.plan()
        incorrecto["clips"][0]["frameStart"] = 2
        with self.assertRaisesRegex(ValueError, "hueco"):
            laboratorio.plano(incorrecto, 6)
        with self.assertRaisesRegex(ValueError, "otra revisión"):
            laboratorio.plano({"plan": self.plan(), "result": {"planRevision": "vieja", "voiceRunId": "v1"}}, 6)

    def test_ventana_y_api_de_labs(self):
        from resumen_editor.servidor import app
        cliente = TestClient(app)
        self.assertIn('id="form-labs"', cliente.get("/").text)
        css = cliente.get("/estudio.css")
        self.assertEqual(css.status_code, 200)
        self.assertIn("panel-importar", css.text)
        imagen = cliente.get("/estudio/imagen/mapache.webp")
        self.assertEqual(imagen.status_code, 200)
        self.assertEqual(imagen.headers["content-type"], "image/webp")
        self.assertEqual(cliente.get("/estudio/imagen/otro.webp").status_code, 404)
        voz = self.dir / "locucion.wav"
        ffmpeg("-i", self.video, "-map", "0:a:0", "-c:a", "pcm_s16le", voz)
        with self.video.open("rb") as archivo, voz.open("rb") as audio:
            respuesta = cliente.post("/api/proyectos/labs", files={
                "video": ("resumen.mp4", archivo, "video/mp4"),
                "mapa": ("montage-plan.json", json.dumps(self.plan()), "application/json"),
                "voz": ("locucion.wav", audio, "audio/wav"),
                "guion": ("guion.txt", "Una frase.", "text/plain"),
            })
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        estado = cliente.get("/api/proyectos/" + respuesta.json()["nombre"]).json()
        self.assertEqual(estado["estado"]["paso"], "auditoria")
        self.assertFalse(estado["trabajando"])

    def test_aprobar_y_retirar_tecnica(self):
        from resumen_editor.cerebro import aprender, conocimiento, reglas_referencia
        from resumen_editor.servidor import app
        fichas, manual = self.dir / "fichas", self.dir / "manual.json"
        carpeta = fichas / "referencia-test"
        archivos.guardar_json(carpeta / "referencia.json", {"archivo": "ejemplo", "foco": "gancho"})
        archivos.guardar_json(carpeta / "ficha.json", {"archivo": "ejemplo"})
        reglas_referencia.proponer(carpeta, "gancho", [], [], {
            "gancho": {"frase": "¿De dónde salió la llave?", "segundos_hasta_la_historia": 5}
        }, 60)
        with patch.object(aprender, "FICHAS", fichas), patch.object(aprender, "MANUAL", manual):
            self.assertEqual(aprender.actualizar_manual()["reglas_aprobadas"], [])
            url = "/api/referencias/referencia-test/tecnicas/1"
            cliente = TestClient(app)
            self.assertEqual(cliente.post(url, data={"accion": "usar"}).status_code, 200)
            aprobadas = json.loads(manual.read_text(encoding="utf-8"))["reglas_aprobadas"]
            self.assertEqual(aprobadas[0]["archivo"], "ejemplo")
            self.assertEqual(cliente.post(url, data={"accion": "descartar"}).status_code, 200)
            self.assertEqual(json.loads(manual.read_text(encoding="utf-8"))["reglas_aprobadas"], [])

    @staticmethod
    def plan():
        return {"version": 1, "totalFrames": 180, "revision": "r1", "voiceRunId": "v1", "clips": [
            {"id": "c1", "paragraphId": "p1", "text": "Una frase.", "sourceStart": 20, "evidenceStart": 20,
             "evidenceEnd": 26, "frameStart": 0, "frames": 180},
        ]}

    def test_render_fallo_preserva_salida_y_exporta_editable(self):
        p = proyecto.Proyecto.crear(self.video)
        p.escribir("guion.json", {"titulo": "Prueba", "frases": [{"id": 1, "texto": "Una frase.", "fuente": [0, 4]}]})
        p.escribir("entender/tomas.json", {"tomas": [{"n": 1, "inicio": 0, "fin": 6}]})
        p.escribir("entender/diagnostico.json", {})
        p.escribir("limpieza.json", {"logo": None, "excluidos": []})
        proyecto.guardar_ajustes({"tamano": [160, 90]})
        voz = p.dir / "voz" / "001.wav"
        voz.parent.mkdir()
        shutil.copy2(self.voz, voz)
        with patch.object(proyecto, "manual", return_value={}), patch.object(p, "revisar"):
            p.montar()
            final = p.dir / "resumen.mp4"
            antes = archivos.huella(final)
            p.escribir("limpieza.json", {"logo": None, "excluidos": [{"inicio": 0, "fin": 6}]})
            with self.assertRaisesRegex(ValueError, "Faltan"):
                p.montar()
            self.assertEqual(archivos.huella(final), antes)
            p.escribir("limpieza.json", {"logo": None, "excluidos": []})
            p.montar()
        mp4, wav, timeline, srt = p.exportar("editable")
        archivos.verificar_av(mp4)
        self.assertTrue(wav.is_file())
        self.assertEqual(srt.read_text(encoding="utf-8"), "1\n00:00:00,000 --> 00:00:02,000\nUna frase.\n")
        with ZipFile(timeline) as archivo:
            self.assertEqual(set(archivo.namelist()), {"montaje.otio", "medios/frase-0001.mp4", "medios/voz-definitiva.wav",
                                                       "subtitulos.srt"})
            self.assertEqual(archivo.read("subtitulos.srt"), srt.read_bytes())
            linea = archivo.read("montaje.otio").decode()
        self.assertEqual(json.loads(linea)["tracks"]["children"][1]["kind"], "Video")
        if shutil.which("otiotool"):
            import opentimelineio as otio
            resultado = otio.adapters.read_from_string(linea, adapter_name="otio_json")
            self.assertEqual(len(resultado.tracks), 2)

    def test_accion_confirmada_se_ve_en_su_instante_y_se_exporta(self):
        origen = self.dir / "accion.mp4"
        ffmpeg("-f", "lavfi", "-i", "color=black:size=160x90:rate=30:duration=6",
               "-vf", "drawbox=x=30:y=20:w=85:h=40:color=red:t=fill:enable='gte(t,2)*lt(t,2.5)'",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", origen)
        p = proyecto.Proyecto.crear(origen)
        p.escribir("guion.json", {"titulo": "Acción", "frases": [
            {"id": 1, "texto": "Abre el cajón.", "fuente": [0, 5]},
            {"id": 2, "texto": "Da un paso atrás.", "fuente": [3, 6]},
        ]})
        p.escribir("entender/tomas.json", {"tomas": [{"n": 1, "inicio": 0, "fin": 6}]})
        p.escribir("entender/diagnostico.json", {})
        p.escribir("limpieza.json", {"logo": None, "excluidos": []})
        proyecto.guardar_ajustes({"tamano": [160, 90], "mostrar_mapache": False})
        (p.dir / "voz").mkdir()
        for id_ in (1, 2):
            shutil.copy2(self.voz, p.dir / f"voz/{id_:03d}.wav")
        from resumen_editor.servidor import app
        cliente = TestClient(app)
        url = f"/api/proyectos/{p.dir.name}/frases/1"
        ancla = {"inicio": 2, "fin": 2.5, "voz": 0.8}
        self.assertEqual(cliente.post(url, data={"texto": "Abre el cajón.", "ancla": json.dumps(ancla)}).status_code, 200)
        self.assertEqual(cliente.post(url, data={"texto": "Abre el cajón.", "ancla": '{"inicio":"NaN"}'}).status_code, 422)
        with patch.object(proyecto, "manual", return_value={}), patch.object(p, "revisar"):
            p.montar()
        mp4, _, paquete, srt = p.exportar("editable")
        registro = p.leer("trabajo/frase_001.json")
        self.assertEqual(registro["ancla"], ancla)
        self.assertEqual(registro["trozos"], [[1.2, 3.2]])
        self.assertIn("00:00:02,133 --> 00:00:04,133\nDa un paso atrás.", srt.read_text(encoding="utf-8"))
        with ZipFile(paquete) as zip_:
            linea = json.loads(zip_.read("montaje.otio"))
        self.assertEqual(linea["tracks"]["children"][1]["children"][0]["metadata"]["momento_imprescindible"], ancla)

        def rojo(instante):
            datos = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", str(instante), "-i", str(mp4),
                                            "-frames:v", "1", "-vf", "crop=2:2:60:40", "-pix_fmt", "rgb24",
                                            "-f", "rawvideo", "-"])
            return datos[0]

        self.assertLess(rojo(0.5), 20)
        self.assertGreater(rojo(1.0), 200)
        self.assertLess(rojo(1.6), 20)
        huella_mp4, huella_zip = archivos.huella(mp4), archivos.huella(paquete)
        imposible = {**ancla, "voz": 1.8}
        self.assertEqual(cliente.post(url, data={"texto": "Abre el cajón.", "ancla": json.dumps(imposible)}).status_code, 200)
        with patch.object(proyecto, "manual", return_value={}), self.assertRaisesRegex(ValueError, "no cabe en la voz"):
            p.montar()
        self.assertEqual(archivos.huella(mp4), huella_mp4)
        self.assertEqual(archivos.huella(paquete), huella_zip)
        self.assertEqual(cliente.post(url, data={"texto": "Abre el cajón.", "ancla": json.dumps(ancla)}).status_code, 200)
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=800:duration=2", p.dir / "voz/001.wav")
        with patch.object(proyecto, "manual", return_value={}), self.assertRaisesRegex(ValueError, "voz de la frase 1 cambió"):
            p.montar()
        self.assertEqual(archivos.huella(mp4), huella_mp4)
        self.assertEqual(cliente.post(url, data={"texto": "Abre el cajón despacio."}).status_code, 200)
        self.assertNotIn("ancla", p.leer("guion.json")["frases"][0])

    def test_rhubarb_y_mapache(self):
        if not animacion.ejecutable() and not os.environ.get("RE_EXIGIR_RHUBARB"):
            self.skipTest("Rhubarb no está en esta máquina")
        frase, _ = interpretar(1, "Una frase. [gesto: remate]", (0, 4), False)
        e = Elector([{"n": 1, "inicio": 0, "fin": 6}], [], {}, {})
        resultado = montaje.montar_frase(frase, self.voz, self.video, [], [], None, (160, 90), self.dir,
                                         elector=e, mapache=True)
        archivos.verificar_av(resultado)
        self.assertTrue((self.dir / "mapache_001.mov").is_file())

    def test_ocho_vistas_tienen_silueta(self):
        self.assertEqual(len(set(animacion.VISTAS)), 8)
        for vista in animacion.VISTAS:
            with self.subTest(vista=vista):
                alfa = animacion.vista(vista).getchannel("A")
                self.assertEqual(alfa.getextrema(), (0, 255))
                self.assertEqual(alfa.getpixel((0, 0)), 0)

    def test_esquina_con_alfa_y_movimiento(self):
        fotogramas = list(animacion._fotogramas((160, 180), .4,
                            [{"start": .1, "end": .35, "value": "D"}], "esquina", "burla", "izquierda", .8))
        centro = fotogramas[7]
        self.assertEqual(centro.getpixel((0, 0))[3], 0)
        self.assertGreater(centro.getchannel("A").getextrema()[1], 230)
        self.assertNotEqual(fotogramas[3].tobytes(), centro.tobytes())

    def test_piper_en_espanol(self):
        if not os.environ.get("RE_VOZ_PIPER"):
            self.skipTest("La voz local se prueba con la descarga de Windows")
        from resumen_editor.voz import VozPiper
        narrador = VozPiper(Path(os.environ["RE_VOZ_PIPER"]))
        frase, _ = interpretar(1, "¿Quién espera a Víctor? Victoria está en el salón.", (0, 5), False)
        wav = narrador.generar(frase, self.dir / "voz-piper.wav")
        self.assertGreater(archivos.duracion_pista(archivos.medios(wav), "audio"), 1)
        archivos.decodificar(wav, "0:a:0")

    def test_piper_pendiente_indica_como_reparar_sin_descargar_pesos(self):
        from resumen_editor import complementos
        self.assertIn(("piper-tts==1.8.0", "piper"), complementos._pedidos())
        p = proyecto.Proyecto.crear(self.video)
        with patch.object(proyecto.importlib.util, "find_spec", return_value=None), patch.object(modelos, "ruta") as ruta:
            with self.assertRaisesRegex(RuntimeError, "Reintentar ahora"):
                p._motor_voz()
        ruta.assert_not_called()

    def test_linea_conserva_cortes_e_inserto(self):
        from resumen_editor.editorial import _planos_editables
        frase, _ = interpretar(1, "Prueba.", (0, 5), False)
        planos = _planos_editables(frase, "frase.mp4",
                                  {"trozos": [(10.0, 11.0), (20.0, 23.0)],
                                   "intervalo_mapache": [2, 3], "mapache": "plano"}, 120)
        self.assertEqual([p["source_range"]["start_time"]["value"] for p in planos], [0, 30, 60, 90])
        self.assertEqual(sum(p["source_range"]["duration"]["value"] for p in planos), 120)

    def test_union_de_varias_frases_cuadra_audio_y_linea(self):
        f, _ = interpretar(1, "Esta es una frase de prueba.", (0, 4), False)
        e = Elector([{"n": 1, "inicio": 0, "fin": 6}], [], {}, {})
        parte = montaje.montar_frase(f, self.voz, self.video, [], [], None, (160, 90), self.dir, elector=e)
        cuadros = montaje._cuadros(parte)
        p = self.dir / "continuo.mp4"
        montaje.unir_resumen([(parte, self.dir / "audio_001.wav", cuadros)] * 25, p, lambda: None)
        self.assertEqual(montaje._cuadros(p), cuadros * 25)
        info = archivos.medios(p)
        esperado = cuadros * 25 / montaje.FPS
        self.assertAlmostEqual(archivos.duracion_pista(info, "video"), esperado, delta=0.015)
        self.assertAlmostEqual(archivos.duracion_pista(info, "audio"), esperado, delta=0.025)

    def test_frase_corta_en_el_fotograma_200(self):
        voz = self.dir / "voz-larga.wav"
        ffmpeg("-f", "lavfi", "-i", "sine=frequency=660:duration=6.513197", voz)
        f, _ = interpretar(1, "Esta frase reproduce el final fraccional.", (0, 7), False)
        e = Elector([{"n": 1, "inicio": 0, "fin": 7}], [], {}, {})

        def render_base(video, trozos, logo, tamano, destino):
            ffmpeg("-f", "lavfi", "-i", "testsrc2=size=160x90:rate=30", "-frames:v", "197", destino)

        with patch.object(montaje, "_render_base", side_effect=render_base):
            pieza = montaje.montar_frase(f, voz, self.video, [], [], None, (160, 90), self.dir, elector=e)
        self.assertEqual(montaje._cuadros(pieza), 200)
        with wave.open(str(self.dir / "audio_001.wav"), "rb") as pista:
            self.assertEqual(pista.getnframes(), 200 * 1470)


if __name__ == "__main__":
    unittest.main()
