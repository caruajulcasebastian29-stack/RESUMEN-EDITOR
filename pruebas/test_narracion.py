"""Correcciones del análisis de la narración: el gancho solo al principio, el cierre solo al final,
y los nombres de personajes o del canal no cuentan como apodos.
Correr con: python -m unittest -v pruebas.test_narracion
"""
import os
import tempfile
import unittest

os.environ["RESUMEN_EDITOR_DATOS"] = tempfile.mkdtemp(prefix="narr-datos-")

from resumen_editor.cerebro import narracion as N  # noqa: E402

TRAMOS = [
    {"inicio": 0.1, "fin": 7.2, "hablante": "narrador", "texto": "Una maestra grosera hará todo por dinero."},
    {"inicio": 7.4, "fin": 19.4, "hablante": "narrador",
     "texto": "Y hoy, malas enseñanzas. La historia comienza con nuestra protagonista Elizabeth, una maestra."},
    {"inicio": 19.4, "fin": 31.8, "hablante": "narrador", "texto": "Y nunca se preocupó por sus alumnos."},
]


def momento(inicio, funcion, recurso="ironia"):
    return {"inicio": inicio, "fin": inicio + 3, "funcion": funcion, "recurso": recurso, "frase": "x",
            "por_que_funciona": "y"}


class Narracion(unittest.TestCase):
    def test_inicio_de_la_historia_sale_de_la_frase(self):
        h = N.inicio_historia(TRAMOS, 54.1)
        self.assertTrue(10 <= h <= 13, h)  # «La historia comienza…» está a mitad del segundo tramo

    def test_sin_frase_de_inicio_se_queda_el_dato_de_la_ia(self):
        self.assertEqual(N.inicio_historia(TRAMOS[:1], 16.0), 16.0)

    def test_gancho_y_cierre_fuera_de_lugar(self):
        m = N.ordenar_funciones([momento(2, "gancho"), momento(90, "gancho"), momento(91, "gancho", "ninguno"),
                                 momento(300, "cierre"), momento(640, "cierre")], historia=12, dur=670)
        self.assertEqual([x["funcion"] for x in m], ["gancho", "tension", "trama", "transicion", "cierre"])
        self.assertIn("corregido", m[1])
        self.assertNotIn("corregido", m[0])

    def test_apodos(self):
        quedan = N.apodos_validos(["Bee", "Cole", "Scott Delacorte", "el pana resumen", "el chico", "el señor Halabi",
                                   "el lindo", "el oficial (por mirón)", "príncipe azul", "bravucón"], TRAMOS)
        self.assertEqual(quedan, ["bravucón", "el lindo", "el oficial", "príncipe azul"])

    def test_corregir_un_analisis_guardado(self):
        previo = {"gancho": {"segundos_hasta_la_historia": 54.1},
                  "ventanas": [{"momentos": [momento(30, "gancho"), momento(100, "cierre")], "apodos": ["Bee", "el lindo"]}]}
        N.corregir(previo, TRAMOS, 600)
        self.assertLess(previo["gancho"]["segundos_hasta_la_historia"], 13)
        self.assertEqual([x["funcion"] for x in previo["ventanas"][0]["momentos"]], ["tension", "transicion"])
        self.assertEqual(previo["ventanas"][0]["apodos"], ["el lindo"])


if __name__ == "__main__":
    unittest.main()
