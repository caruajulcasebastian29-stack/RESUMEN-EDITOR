"""Momentos clave: qué toma mostrar con cada acción, cuándo aguantar una reacción y cuándo entra el mapache.
Correr con: python -m unittest -v pruebas.test_momentos_clave

Los tres fragmentos del plan de la partida, con datos sintéticos:
  1. acción sin diálogo,
  2. comedia con reacción,
  3. suspenso con sonido original.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

from resumen_editor.cerebro import momentos_clave as M

PERSONAJES = [{"nombre": "Tessa", "aspecto": "mujer rubia de cabello largo", "papel": "protagonista"},
              {"nombre": "Ed", "aspecto": "hombre de lentes y camisa a cuadros", "papel": "protagonista"}]


def tomas_y_vistas(*descripciones, largo=2.0, desde=0.0):
    tomas, vistas = [], []
    for i, d in enumerate(descripciones, 1):
        tomas.append({"n": i, "inicio": desde + (i - 1) * largo, "fin": desde + i * largo})
        vistas.append({"n": i, "tipo": "pelicula", "descripcion": d, "personajes": [], "emocion": ""})
    return tomas, vistas


class MomentosClave(unittest.TestCase):
    def test_accion_sin_dialogo_entra_con_el_verbo(self):
        # 1) «Tessa abre la puerta»: la toma que lo muestra y el golpe de la puerta marcan el instante
        tomas, vistas = tomas_y_vistas("Un pasillo vacío de noche.",
                                       "Una mujer rubia abre una puerta de madera con cuidado.",
                                       "Un hombre mira por la ventana.", desde=10.0)
        sonidos = {"eventos": [{"tipo": "pasos_puerta", "inicio": 12.8, "fin": 13.5, "fuerza": 0.6}]}
        r = M.proponer([{"id": 1, "texto": "Entonces Tessa abre la puerta muy despacio.", "fuente": [10, 16],
                         "dur_voz": 2.6}], tomas, vistas, {"personajes": PERSONAJES}, sonidos)
        f = r["frases"][0]
        self.assertEqual(f["tratamiento"], "accion")
        self.assertEqual(f["toma"]["n"], 2)
        self.assertEqual(f["confianza"], "alta")
        self.assertEqual(f["palabra"], "abre")
        self.assertAlmostEqual(f["ancla"]["inicio"], 12.5, delta=0.01)   # 0,3 s antes del golpe
        self.assertGreater(f["ancla"]["voz"], 0.5)                       # cuando la voz dice «abre», no al inicio
        self.assertLess(f["ancla"]["voz"], 1.5)
        self.assertEqual(f["estado"], "por_confirmar")

    def test_tiempos_medidos_de_la_voz_mandan(self):
        tomas, vistas = tomas_y_vistas("Una mujer rubia abre una puerta.", largo=6.0)
        sonidos = {"eventos": [{"tipo": "pasos_puerta", "inicio": 2.0, "fin": 2.5}]}
        r = M.proponer([{"id": 1, "texto": "Tessa abre la puerta", "fuente": [0, 6], "dur_voz": 2.0,
                         "tiempos": [0.5, 1.4, 1.6, 2.0]}], tomas, vistas, {"personajes": PERSONAJES}, sonidos)
        f = r["frases"][0]
        self.assertEqual(f["instante"]["voz"], 0.5)        # «abre» empieza donde terminó «Tessa»
        self.assertEqual(f["instante"]["pelicula"], 2.0)   # y ahí suena la puerta
        self.assertEqual(f["ancla"], {"inicio": 1.7, "fin": 2.9, "voz": 0.2})  # el margen previo va antes
        self.assertFalse(f["evidencia"]["voz_estimada"])
        self.assertTrue(f["cabe_en_una_toma"])

    def test_avisa_cuando_la_marca_no_cabe_en_una_toma(self):
        # hoy cortes.Elector._elegir_ancla exige que toda la frase salga de la toma marcada
        tomas, vistas = tomas_y_vistas("Un pasillo.", "Una mujer abre una puerta.", "Un pasillo.", largo=1.5)
        sonidos = {"eventos": [{"tipo": "pasos_puerta", "inicio": 2.0, "fin": 2.4}]}
        r = M.proponer([{"id": 1, "texto": "Tessa abre la puerta y entra a la casa de su vecino.",
                         "fuente": [0, 4.5], "dur_voz": 3.5}], tomas, vistas, {"personajes": PERSONAJES}, sonidos)
        f = r["frases"][0]
        self.assertFalse(f["cabe_en_una_toma"])
        self.assertIn("dividir la frase", f["aviso"])
        self.assertEqual(r["resumen"]["anclas_que_no_caben"], 1)

    def test_comedia_aguanta_la_reaccion_y_remata_el_mapache(self):
        # 2) comedia: la cara de sorpresa se aguanta; el comentario lo remata el mapache
        tomas, vistas = tomas_y_vistas("Un aula con alumnos sentados.",
                                       "Primer plano de un hombre de lentes con expresión de sorpresa y la boca abierta.",
                                       largo=2.4)
        frases = [{"id": 1, "texto": "Ed se queda sorprendido con la pregunta.", "fuente": [0, 4.8], "dur_voz": 2.2},
                  {"id": 2, "texto": "Obvio, nadie le enseñó eso en la universidad.", "fuente": [2.4, 4.8],
                   "dur_voz": 2.4}]
        r = M.proponer(frases, tomas, vistas, {"personajes": PERSONAJES})
        reaccion, remate = r["frases"]
        self.assertEqual(reaccion["tratamiento"], "aguantar_reaccion")
        self.assertEqual(reaccion["toma"]["n"], 2)
        self.assertGreaterEqual(reaccion["aguantar_s"], 1.6)
        self.assertEqual(remate["tratamiento"], "remate_mapache")
        self.assertEqual(remate["gesto"], "remate")
        self.assertIsNone(remate.get("ancla"))

    def test_el_mapache_no_aparece_a_cada_rato(self):
        tomas, vistas = tomas_y_vistas("Un aula.", largo=60.0)
        frases = [{"id": i, "texto": "Obvio, qué podría salir mal.", "fuente": [0, 60], "dur_voz": 3.0}
                  for i in range(1, 11)]                     # 10 remates en 30 s de voz
        r = M.proponer(frases, tomas, vistas)
        activos = [x for x in r["frases"] if x["estado"] == "por_confirmar"]
        self.assertEqual(len(activos), M.REMATES_POR_MINUTO)  # 30 s cuentan como un minuto como mínimo

    def test_suspenso_con_sonido_original(self):
        # 3) suspenso: el disparo de la película marca el instante exacto
        tomas, vistas = tomas_y_vistas("Un bosque oscuro con niebla.", "Una figura entre los árboles.",
                                       "Un hombre cae al suelo en la oscuridad.", desde=18.0)
        sonidos = {"eventos": [{"tipo": "disparo_o_explosion", "inicio": 20.6, "fin": 21.2, "fuerza": 0.7}]}
        r = M.proponer([{"id": 3, "texto": "Alguien le dispara desde la oscuridad.", "fuente": [18, 24],
                         "dur_voz": 2.4}], tomas, vistas, None, sonidos)
        f = r["frases"][0]
        self.assertEqual(f["tratamiento"], "accion")
        self.assertEqual(f["toma"]["n"], 2)                       # la del disparo, aunque la imagen no lo diga
        self.assertEqual(f["evidencia"]["sonido"]["tipo"], "disparo_o_explosion")
        self.assertAlmostEqual(f["ancla"]["inicio"], 20.3, delta=0.01)

    def test_gancho_no_adelanta_la_revelacion(self):
        tomas, vistas = tomas_y_vistas("Un hombre cae al suelo tras un disparo.", largo=2.0, desde=90.0)
        sonidos = {"eventos": [{"tipo": "disparo_o_explosion", "inicio": 90.5, "fin": 91.0}]}
        mapa = {"hechos": [{"inicio": 85, "fin": 100, "importancia": 5}]}
        r = M.proponer([{"id": 1, "texto": "Pero alguien le dispara.", "fuente": [90, 92], "gancho": True,
                         "dur_voz": 1.5}], tomas, vistas, mapa, sonidos, dur_pelicula=100.0)
        f = r["frases"][0]
        self.assertTrue(f["evidencia_insuficiente"])
        self.assertIsNone(f.get("ancla"))
        self.assertIn("revelación", f["descartadas"][0]["motivo"])

    def test_uso_figurado_no_es_accion(self):
        tomas, vistas = tomas_y_vistas("Una mujer rubia agarra una taza.", largo=4.0)
        r = M.proponer([{"id": 1, "texto": "Tessa le agarró mucha confianza a su compañera.", "fuente": [0, 4],
                         "dur_voz": 2.5}], tomas, vistas, {"personajes": PERSONAJES})
        self.assertEqual(r["frases"], [])

    def test_sin_respaldo_en_la_imagen_no_se_marca(self):
        tomas, vistas = tomas_y_vistas("Un paisaje de montañas.", "Una calle con autos.")
        r = M.proponer([{"id": 1, "texto": "Ed abraza a su madre.", "fuente": [0, 4], "dur_voz": 1.8}],
                       tomas, vistas, {"personajes": PERSONAJES})
        f = r["frases"][0]
        self.assertTrue(f["evidencia_insuficiente"])
        self.assertIsNone(f.get("ancla"))

    def test_movimiento_marca_el_instante(self):
        # video sintético: negro hasta 1,2 s y blanco después; el instante de cambio es la acción
        d = Path(tempfile.mkdtemp(prefix="momentos-"))
        video = d / "v.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=64x36:r=10:d=1.2",
                        "-f", "lavfi", "-i", "color=white:s=64x36:r=10:d=1.8", "-filter_complex",
                        "[0][1]concat=n=2:v=1[v]", "-map", "[v]", str(video)], check=True)
        t = M._movimiento(video, 0.0, 3.0)
        self.assertIsNotNone(t)
        self.assertAlmostEqual(t, 1.2, delta=0.15)

    # ---- revisión de Codex del PR #12 (casos reproducibles)
    def test_propuestas_en_el_formato_del_editor(self):
        import hashlib
        import json
        d = Path(tempfile.mkdtemp(prefix="momentos-proy-"))
        (d / "entender").mkdir()
        guion = {"frases": [{"id": 1, "texto": "Tessa abre la puerta", "fuente": [10, 16]}]}
        (d / "guion.json").write_text(json.dumps(guion), encoding="utf-8")
        tomas, vistas = tomas_y_vistas("Una mujer rubia abre una puerta de madera.", largo=6.0, desde=10.0)
        (d / "entender" / "tomas.json").write_text(json.dumps({"tomas": tomas}), encoding="utf-8")
        (d / "entender" / "imagen.json").write_text(json.dumps(vistas), encoding="utf-8")
        (d / "entender" / "mapa.json").write_text(json.dumps({"personajes": PERSONAJES, "hechos": []}),
                                                   encoding="utf-8")
        (d / "entender" / "sonidos.json").write_text(json.dumps(
            {"eventos": [{"tipo": "pasos_puerta", "inicio": 12.0, "fin": 12.5}]}), encoding="utf-8")
        M.para_proyecto(d)
        cortes = json.loads((d / "entender" / "cortes-propuestos.json").read_text(encoding="utf-8"))
        self.assertEqual(cortes["version"], 1)
        self.assertEqual(cortes["huella_guion"], hashlib.sha256((d / "guion.json").read_bytes()).hexdigest())
        e = cortes["propuestas"][0]
        self.assertEqual(e["frase_id"], 1)
        self.assertIsInstance(e["frase_id"], int)
        self.assertLess(e["inicio"], e["fin"])
        self.assertTrue(10 <= e["inicio"] and e["fin"] <= 16)           # dentro de la evidencia
        self.assertTrue(e["inicio"] <= e["ancla_sugerida"]["inicio"])    # la acción queda dentro del tramo
        self.assertTrue(e["motivo"])
        self.assertTrue((d / "momentos_clave.json").is_file())          # el informe completo se conserva

    def test_gancho_no_muestra_la_revelacion_al_final_de_la_toma(self):
        # toma 69–74 s, hecho clave desde 71 s y el golpe a 71,6 s: no se marca nada desde 71 s
        tomas = [{"n": 1, "inicio": 69.0, "fin": 74.0}]
        vistas = [{"n": 1, "tipo": "pelicula", "descripcion": "Una mujer abre una puerta y entra.", "personajes": []}]
        sonidos = {"eventos": [{"tipo": "pasos_puerta", "inicio": 71.6, "fin": 72.0}]}
        mapa = {"hechos": [{"inicio": 71, "fin": 80, "importancia": 5}]}
        r = M.proponer([{"id": 1, "texto": "Pero ella abre la puerta.", "fuente": [69, 74], "gancho": True,
                         "dur_voz": 1.6}], tomas, vistas, mapa, sonidos, dur_pelicula=200.0)
        f = r["frases"][0]
        self.assertIsNone(f["evidencia"]["sonido"])                     # el golpe de la revelación no cuenta
        if f.get("ancla"):
            self.assertLessEqual(f["ancla"]["fin"], 71.0)
        if f.get("corte"):
            self.assertLessEqual(f["corte"][1], 71.0)
        self.assertLessEqual(f["toma"]["fin"], 71.0)

    def test_negacion_no_marca_la_accion(self):
        tomas, vistas = tomas_y_vistas("Un hombre abre una puerta.", largo=4.0)
        sonidos = {"eventos": [{"tipo": "pasos_puerta", "inicio": 1.5, "fin": 2.0}]}
        personajes = [{"nombre": "Ana", "aspecto": "mujer morena de cabello corto"}]
        for texto in ("Ana no abre la puerta.", "Ana intenta abrir la puerta.", "Si Ana abre la puerta, se acaba todo."):
            f = M.proponer([{"id": 1, "texto": texto, "fuente": [0, 4], "dur_voz": 2.0}], tomas, vistas,
                           {"personajes": personajes}, sonidos)["frases"][0]
            self.assertTrue(f["evidencia_insuficiente"], texto)
            self.assertIsNone(f.get("ancla"), texto)
            self.assertNotIn("corte", f, texto)

    def test_quien_hace_la_accion(self):
        # puerta + ruido, pero la toma muestra a un hombre y la frase habla de Ana: candidato, no prueba
        tomas, vistas = tomas_y_vistas("Un hombre abre una puerta.", largo=4.0)
        sonidos = {"eventos": [{"tipo": "pasos_puerta", "inicio": 1.5, "fin": 2.0}]}
        personajes = [{"nombre": "Ana", "aspecto": "morena de cabello corto"}]
        f = M.proponer([{"id": 1, "texto": "Ana abre la puerta.", "fuente": [0, 4], "dur_voz": 2.0}], tomas, vistas,
                       {"personajes": personajes}, sonidos)["frases"][0]
        self.assertEqual(f["confianza"], "media")
        self.assertIn("quién hace la acción", f["aviso"])

    def test_tiempos_incompletos_siguen_siendo_estimados(self):
        tomas, vistas = tomas_y_vistas("Una mujer rubia abre una puerta.", largo=6.0)
        sonidos = {"eventos": [{"tipo": "pasos_puerta", "inicio": 2.0, "fin": 2.5}]}
        f = M.proponer([{"id": 1, "texto": "Tessa abre la puerta", "fuente": [0, 6], "dur_voz": 2.0,
                         "tiempos": [0.7]}], tomas, vistas, {"personajes": PERSONAJES}, sonidos)["frases"][0]
        self.assertTrue(f["evidencia"]["voz_estimada"])

    def test_el_golpe_cae_con_el_verbo(self):
        # verbo medido a 0,50 s y golpe a 2,00 s: en el montaje el golpe tiene que sonar a 0,50 s, no a 0,80 s
        tomas, vistas = tomas_y_vistas("Una mujer rubia abre una puerta.", largo=6.0)
        sonidos = {"eventos": [{"tipo": "pasos_puerta", "inicio": 2.0, "fin": 2.5}]}
        f = M.proponer([{"id": 1, "texto": "Tessa abre la puerta", "fuente": [0, 6], "dur_voz": 2.0,
                         "tiempos": [0.5, 1.4, 1.6, 2.0]}], tomas, vistas, {"personajes": PERSONAJES},
                       sonidos)["frases"][0]
        a = f["ancla"]
        desde = a["inicio"] - a["voz"]                     # segundo de la película al empezar la voz
        self.assertAlmostEqual(desde + f["instante"]["voz"], f["instante"]["pelicula"], places=2)
        self.assertAlmostEqual(desde + 0.5, 2.0, places=2)


if __name__ == "__main__":
    unittest.main()
