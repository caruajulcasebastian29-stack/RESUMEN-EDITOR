"""Notas que mandan: sus reglas se quedan tal cual al juntar, aunque las demás tengan más fuentes.
Correr con: python -m unittest -v pruebas.test_normas
"""
import os
import tempfile
import unittest
from pathlib import Path

os.environ["RESUMEN_EDITOR_DATOS"] = tempfile.mkdtemp(prefix="normas-datos-")

from resumen_editor.cerebro import conocimiento, estudio, ia  # noqa: E402


def regla(texto, fuente, tema="voz"):
    return {"tema": tema, "regla": texto, "ejemplo": "ej", "cuando": "siempre", "fuente": fuente}


class Normas(unittest.TestCase):
    def setUp(self):
        self.antes = (conocimiento.CARPETA, ia.estructurado)
        conocimiento.CARPETA = Path(tempfile.mkdtemp(prefix="normas-conoc-"))
        notas = conocimiento.CARPETA / "notas"
        notas.mkdir()
        (notas / "claude-04-correcciones.md").write_text("Prioridad: manda\n\n# Correcciones\n- La voz es aguda.\n",
                                                         encoding="utf-8")
        (notas / "video-6-ferdan.md").write_text("# Video 6\nLa voz es ronca.\n", encoding="utf-8")
        (notas / "otra.md").write_text("# Otra\n\nTexto que dice Prioridad: manda más abajo, en el cuerpo.\n",
                                       encoding="utf-8")
        self.pedidos = []

    def tearDown(self):
        conocimiento.CARPETA, ia.estructurado = self.antes

    def test_solo_cuenta_la_marca_al_principio(self):
        self.assertEqual(estudio.normas(), {"claude-04-correcciones"})

    def test_la_norma_gana_aunque_tenga_menos_fuentes(self):
        def falso(pedido, modelo, **kw):
            self.pedidos.append(pedido)
            return estudio.Reglas(reglas=[estudio.Regla(tema="voz", regla="Habla a 200 palabras por minuto",
                                                        ejemplo="ej", cuando="siempre")])
        ia.estructurado = falso
        crudas = [regla("La voz es aguda, no ronca", "claude-04-correcciones")] + \
                 [regla("La voz es ronca", f"video-{i}") for i in range(6)] + \
                 [regla("Habla a 200 palabras por minuto", "video-1")]
        r = estudio._juntar(crudas, lambda m, p: None)["voz"]
        self.assertEqual(r[0]["regla"], "La voz es aguda, no ronca")
        self.assertTrue(r[0]["manda"])
        self.assertEqual(len(self.pedidos), 1)
        self.assertIn("REGLAS QUE MANDAN", self.pedidos[0])
        self.assertIn("La voz es aguda, no ronca", self.pedidos[0])
        self.assertNotIn("claude-04-correcciones]", self.pedidos[0])  # la norma no va mezclada con las otras

    def test_si_la_ia_falla_quedan_solo_las_normas(self):
        def falla(*a, **kw):
            raise ia.ErrorIA("sin modelo")
        ia.estructurado = falla
        crudas = [regla("La voz es aguda", "claude-04-correcciones"), regla("La voz es ronca", "video-1")]
        r = estudio._juntar(crudas, lambda m, p: None)["voz"]
        self.assertEqual([x["regla"] for x in r], ["La voz es aguda"])

    def test_sin_normas_se_junta_como_antes(self):
        crudas = [regla("Corta cada 2 s", "video-1", "cortes"), regla("Corta rápido", "video-2", "cortes")]
        r = estudio._juntar(crudas, lambda m, p: None)["cortes"]
        self.assertEqual(len(r), 2)
        self.assertNotIn("manda", r[0])


if __name__ == "__main__":
    unittest.main()
