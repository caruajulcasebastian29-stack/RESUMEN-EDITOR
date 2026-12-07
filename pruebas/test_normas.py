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

    def test_reglas_escritas_y_prohibidas(self):
        texto = "Prioridad: manda\n\n- [voz] La voz es aguda y cantada.\n- [prohibido] tranqui mana\n" \
                "- [inventado] no es tema\n- texto sin tema\n"
        reglas, prohibido = estudio.escritas(texto)
        self.assertEqual([(r["tema"], r["regla"]) for r in reglas], [("voz", "La voz es aguda y cantada.")])
        self.assertEqual(prohibido, ["tranqui mana"])

    def test_lo_prohibido_y_lo_repetido_se_quita(self):
        (conocimiento.CARPETA / "notas" / "claude-04-correcciones.md").write_text(
            "Prioridad: manda\n\n- [personaje] El mapache es el narrador.\n- [prohibido] polo turquesa\n"
            "- [prohibido] Tranqui mana\n", encoding="utf-8")
        ia.estructurado = lambda *a, **kw: estudio.Reglas(reglas=[])
        crudas = [regla("El mapache es el narrador.", "claude-04-correcciones", "personaje"),
                  regla("1. El mapache es el narrador", "video-1", "personaje"),
                  regla("Usa un muñeco con POLO TURQUESA encima", "video-2", "personaje"),
                  regla("Dice «tranqui maná» cada 10 s", "video-3", "humor"),
                  regla("Pone rótulos con nombres", "video-4", "humor")]
        r = estudio._juntar(crudas, lambda m, p: None)
        self.assertEqual([x["regla"] for x in r["personaje"]], ["El mapache es el narrador."])
        self.assertEqual([x["regla"] for x in r["humor"]], ["Pone rótulos con nombres"])

    def test_la_nota_con_reglas_escritas_no_pasa_por_la_ia(self):
        (conocimiento.CARPETA / "notas" / "claude-04-correcciones.md").write_text(
            "Prioridad: manda\n\n# Correcciones\n- [voz] La voz es aguda.\n", encoding="utf-8")
        (conocimiento.CARPETA / "notas" / "otra.md").unlink()
        llamadas = []

        def falso(pedido, modelo, **kw):
            llamadas.append(pedido)
            return estudio.Reglas(reglas=[estudio.Regla(tema="voz", regla="La voz es ronca", ejemplo="e", cuando="c")])
        ia.estructurado = falso
        antes = estudio._fuentes
        estudio._fuentes = lambda: [(r.stem, r.read_text(encoding="utf-8"))
                                    for r in sorted((conocimiento.CARPETA / "notas").glob("*.md"))]
        try:
            crudas = estudio._leer_y_sacar_reglas(lambda m, p: None)
        finally:
            estudio._fuentes = antes
        de_norma = [r for r in crudas if r["fuente"] == "claude-04-correcciones"]
        self.assertEqual([r["regla"] for r in de_norma], ["La voz es aguda."])
        self.assertEqual(len(llamadas), 1)  # solo la nota video-6-ferdan pasó por la IA
        self.assertIn("video-6-ferdan", llamadas[0])

    def test_repetida_con_otras_palabras(self):
        fija = [regla("La voz del mapache es aguda y muy cantada: tono normal cerca de 190 Hz", "claude-01")]
        otras = [regla("1. La voz del mapache es aguda y muy cantada, con tono normal de unos 190 Hz y subidas", "v1"),
                 regla("Habla casi todo el tiempo: entre el 95 y el 99 por ciento del video tiene voz", "v2")]
        quedan = estudio._limpias(otras, fija, [])
        self.assertEqual([r["fuente"] for r in quedan], ["v2"])

    def test_examen_pregunta_por_las_reglas_que_mandan_con_su_respuesta_exacta(self):
        (conocimiento.CARPETA / "notas" / "claude-04-correcciones.md").write_text(
            "Prioridad: manda\n\n- [humor] Las reacciones cortas no avanzan la historia.\n", encoding="utf-8")

        def falso(pedido, modelo, **kw):  # la IA se equivoca a propósito en la respuesta
            return estudio.Pregunta(pregunta="¿Las reacciones avanzan la historia?", respuesta="Sí, la avanzan")
        ia.estructurado = falso
        p = estudio._preguntas_de_normas()
        self.assertEqual(len(p), 1)
        self.assertEqual(p[0]["respuesta"], "Las reacciones cortas no avanzan la historia.")
        self.assertEqual(p[0]["fuente"], "claude-04-correcciones")


if __name__ == "__main__":
    unittest.main()
