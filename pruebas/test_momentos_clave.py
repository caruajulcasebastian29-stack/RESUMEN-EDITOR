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
        self.assertEqual(f["ancla"]["voz"], 0.5)     # «abre» empieza donde terminó «Tessa»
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


if __name__ == "__main__":
    unittest.main()
