import json
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from resumen_editor import archivos, servidor as s
from resumen_editor.cerebro import analisis_previos, aprender, cola, estudio, memoria, personaje


class Continuidad(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.raiz = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.fichas = self.raiz / "referencias"
        for obj, campos in (
            (aprender, {"DATOS": self.raiz, "FICHAS": self.fichas, "MANUAL": self.raiz / "manual.json"}),
            (cola, {"FICHAS": self.fichas, "ARCHIVO": self.fichas / "_cola.json"}),
            (s, {"REANUDAR": self.raiz / "reanudar_al_abrir.json",
                 "_cerrando": threading.Event(),
                 "_ref": {"hilo": None, "parar": threading.Event()},
                 "_est": {"hilo": None, "parar": threading.Event()},
                 "_importacion": {"hilo": None, "parar": threading.Event(), "carpeta": None, "progreso": 0}}),
            (estudio, {"CARPETA": self.raiz / "estudio", "ESTADO": self.raiz / "estudio" / "estado.json",
                       "REGLAS": self.raiz / "estudio" / "reglas.json", "EXAMEN": self.raiz / "estudio" / "examen.json"}),
        ):
            for clave, valor in campos.items():
                stack.enter_context(patch.object(obj, clave, valor))
        self.cliente = stack.enter_context(TestClient(s.app))

    def esperar(self, condicion):
        for _ in range(160):
            if condicion():
                return
            time.sleep(0.03)
        self.fail("El trabajo de prueba no terminó")

    def test_busca_video_de_la_pc_sin_copiarlo(self):
        carpeta = self.raiz / "fuente"
        carpeta.mkdir()
        video = carpeta / "Mi Resumen.mp4"
        video.write_bytes(b"original")
        archivos.guardar_json(self.raiz / "referencias_extra.json", [str(carpeta)])
        self.assertTrue(s._video_de("mi-resumen").samefile(video))
        with patch.object(s, "_empezar_estudio") as iniciar:
            self.assertEqual(self.cliente.post("/api/referencias/reanudar/mi-resumen").status_code, 200)
            iniciar.assert_called_once_with(video.resolve(), "mi-resumen")

    def test_cola_estudia_homonimos_y_no_borra_fuentes(self):
        def ficticio(video, aviso, *, video_id):
            self.assertEqual(video.read_bytes(), video.parent.name.encode())
            carpeta = self.fichas / video_id
            (carpeta / "voz.wav").write_bytes(b"temporal")
            archivos.guardar_json(carpeta / "ficha.json", {"archivo": video.name})

        videos = [self.raiz / n / "resumen.mp4" for n in ("primero", "segundo")]
        with patch.object(aprender, "aprender", side_effect=ficticio):
            for v in videos:
                v.parent.mkdir()
                v.write_bytes(v.parent.name.encode())
                r = self.cliente.post("/api/referencias/carpeta", data={"carpeta": str(v.parent)})
                self.assertEqual(r.status_code, 200, r.text)
                self.esperar(lambda: cola.siguiente() is None and not (s._ref["hilo"] and s._ref["hilo"].is_alive()))
        self.assertEqual(len(list(self.fichas.glob("*/ficha.json"))), 2)
        self.assertFalse(list(self.fichas.glob("*/voz.wav")))
        self.assertTrue(all(v.is_file() for v in videos))
        self.assertFalse((self.raiz / "referencias_videos").exists())

    def test_importacion_por_http_y_carpeta_vacia(self):
        ruta = self.raiz / "notas"
        archivos.guardar_json(ruta / "video 1" / "transcripcion.json", [])
        url = "/api/conocimiento/importar"
        with patch.object(analisis_previos, "importar", return_value={"videos": [], "filas": 5}) as importar:
            self.assertEqual(self.cliente.post(url, data={"carpeta": ""}).status_code, 422)
            self.assertEqual(self.cliente.post(url, data={"carpeta": str(ruta)}).status_code, 200)
            self.esperar(lambda: not s._importacion_activa())
            self.assertTrue(importar.called)
            self.assertEqual(self.cliente.get(url).json()["resultado"]["filas"], 5)

    def test_cerrar_escribe_el_punto_de_reanudacion_y_espera(self):
        servidor = SimpleNamespace(should_exit=False)
        activo = threading.Event()
        activo.set()
        with patch.object(s, "_servidor", servidor), patch.object(s, "_trabajos", side_effect=lambda: {
            "referencia": None, "estudio": activo.is_set(), "personaje": False,
            "proyectos": [], "exportando": [], "descarga": False, "importacion": None
        }):
            self.assertEqual(self.cliente.post("/api/salir").status_code, 200)
            self.assertTrue(json.loads(s.REANUDAR.read_text(encoding="utf-8"))["estudio"])
            self.assertTrue(s._est["parar"].is_set())
            self.assertFalse(servidor.should_exit)
            activo.clear()
            self.esperar(lambda: servidor.should_exit)

    def test_estado_huerfano_se_muestra_y_se_retoma_al_arrancar(self):
        estudio._estado(trabajando=True, progreso=70, mensaje="Examen: pregunta 5")
        from resumen_editor.cerebro import ia
        with patch.object(ia, "disponible", return_value=True), patch.object(ia, "instalados", return_value=[ia.MODELOS["rapido"], ia.MODELOS["embeddings"]]), patch.object(s, "_repasar") as repasar:
            self.assertTrue(self.cliente.get("/api/estudio").json()["pausado"])
            s._al_arrancar()
            repasar.assert_called_once_with(forzar=True)
        self.assertTrue(estudio._estado()["interrumpido"])

    def test_examen_recupera_pregunta_contestada(self):
        preguntas = [{"pregunta": f"Pregunta {i}", "respuesta": "Sí"} for i in (1, 2)]
        with patch.object(estudio, "_responder", return_value="Sí") as responder, patch.object(
            estudio.ia, "estructurado", return_value=SimpleNamespace(correcta=True, falta="")
        ):
            def interrumpir(mensaje, _):
                if "pregunta 2" in mensaje:
                    raise s.P.Cancelado()
            with self.assertRaises(s.P.Cancelado):
                estudio._examen({}, interrumpir, [dict(p) for p in preguntas])
            estudio._examen({}, lambda *_: None, [dict(p) for p in preguntas])
            self.assertEqual(responder.call_count, 2)

    def test_perfil_manual_solo_actualiza_medidas_y_clips(self):
        perfil = self.raiz / "perfil.json"
        archivos.guardar_json(perfil, {"editado_a_mano": True, "como_habla": "Panameño de barrio"})
        archivos.guardar_json(self.raiz / "clip" / "lineas.json",
                              {"video": "v", "archivo": "a.mp4", "rol": "calma", "lineas": []})
        with patch.object(personaje, "PERFIL", perfil), patch.object(personaje, "CARPETA", self.raiz), patch.object(
            personaje.ia, "estructurado", side_effect=AssertionError("No debe generar otro perfil")
        ):
            nuevo = personaje.armar_perfil()
        self.assertEqual(nuevo["como_habla"], "Panameño de barrio")
        self.assertEqual(nuevo["clips"][0]["archivo"], "a.mp4")
        self.assertIn("numeros", nuevo)

    def test_reemplazo_atomico_de_la_memoria(self):
        def fila(frase, video="previo:uno"):
            return {"video": video, "inicio": 0., "funcion": "gancho", "recurso": "inicio",
                    "frase": frase, "por_que": "motivo", "tono": ""}
        with patch.object(memoria, "CARPETA", self.raiz / "memoria"), patch.object(
            memoria.ia, "vectores", side_effect=lambda textos: [[0.1, 0.2] for _ in textos]
        ):
            memoria.guardar_filas([fila("vieja"), fila("intacta", "previo:dos")])
            with patch.object(memoria.ia, "vectores", side_effect=RuntimeError("Interrumpida")):
                with self.assertRaises(RuntimeError):
                    memoria.guardar_filas([fila("nueva")], reemplazar_video="previo:uno")
            tabla = memoria._db().open_table(memoria.TABLA)
            self.assertEqual({r["frase"] for r in tabla.to_arrow().to_pylist()}, {"vieja", "intacta"})
            memoria.guardar_filas([fila("nueva")], reemplazar_video="previo:uno")
            tabla = memoria._db().open_table(memoria.TABLA)
            self.assertEqual({r["frase"] for r in tabla.to_arrow().to_pylist()}, {"nueva", "intacta"})
