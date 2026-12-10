"""Fallas del aprendizaje encontradas en los videos 4.4 y 8.8, y sus arreglos.
Correr con: python -m unittest -v pruebas.test_aprendizaje
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ["RESUMEN_EDITOR_DATOS"] = tempfile.mkdtemp(prefix="apr-datos-")

from resumen_editor.cerebro import comprension, imagen, reglas_referencia  # noqa: E402


def vista(n, tipo="pelicula", descripcion="dos personas hablan en una cocina", superpuesto=()):
    return {"n": n, "tipo": tipo, "descripcion": descripcion, "personajes": [], "emocion": "", "texto": "",
            "superpuesto": [{"que": q, "lugar": l} for q, l in superpuesto]}


class Imagen(unittest.TestCase):
    def test_el_logo_del_canal_no_es_su_personaje(self):
        # como en el 8.8: el logo «el pana resumen» en casi todas las tomas y el modelo copiando el pedido
        vistas = [vista(i, "personaje_del_canal", "aparece la mascota o avatar del canal (dibujo o personaje animado "
                        "que no es de la película)", [("el pana resumen", "abajo_derecha")]) for i in range(8)]
        vistas += [vista(8, "personaje_del_canal", "un dibujo de un gato en la esquina inferior derecha"),
                   vista(9, "personaje_del_canal", "un personaje animado de un mapache habla a cámara")]
        c = imagen.corregir(vistas)
        self.assertEqual([v["tipo"] for v in c].count("pelicula"), 9)
        self.assertEqual(c[9]["tipo"], "personaje_del_canal")
        self.assertTrue(c[0]["superpuesto"][0]["que"].startswith("marca de agua"))
        self.assertEqual(imagen.resumen(c, [{"n": i, "inicio": i, "fin": i + 1} for i in range(10)])
                         ["tomas_con_personaje_del_canal"], 0)

    def test_un_canal_con_avatar_de_verdad_no_se_toca(self):
        vistas = [vista(i) for i in range(8)] + [vista(8, "personaje_del_canal", "un dibujo animado de un perro"),
                                                 vista(9, "personaje_del_canal", "un dibujo animado de un perro")]
        c = imagen.corregir(vistas)
        self.assertEqual([v["tipo"] for v in c].count("personaje_del_canal"), 2)
        self.assertFalse(any(v.get("corregido") for v in c))

    def test_la_ultima_toma_sin_imagen_no_tumba_el_estudio(self):
        # como en el 6.6: la última toma dura 0,07 s y su mitad cae después del último fotograma
        import subprocess
        d = Path(tempfile.mkdtemp(prefix="apr-foto-"))
        video = d / "v.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=2:r=25",
                        "-f", "lavfi", "-i", "anullsrc=d=2.2", "-shortest", "-c:v", "libx264", str(video)], check=True)
        foto = imagen._fotograma(video, 2.15, d / "f.jpg")
        self.assertTrue(foto.exists())
        with self.assertRaises(imagen.SinFotograma):
            imagen._fotograma(video, 99.0, d / "g.jpg")

    def test_pocas_tomas_mal_marcadas_tambien_se_corrigen(self):
        # como en el 5.5: 82 de 275 (menos del 40 %) marcadas como personaje del canal describiendo la película
        vistas = [vista(i) for i in range(7)] + [vista(7, "personaje_del_canal", "un personaje de la película está en una cama"),
                                                 vista(8, "personaje_del_canal", "un hombre de traje habla por teléfono"),
                                                 vista(9, "personaje_del_canal", "un dibujo animado de un perro saluda")]
        c = imagen.corregir(vistas)
        self.assertEqual([v["tipo"] for v in c].count("personaje_del_canal"), 1)
        self.assertEqual(c[9]["tipo"], "personaje_del_canal")


class Comprension(unittest.TestCase):
    def test_usa_el_modelo_rapido_y_no_ve_al_mapache(self):
        self.assertEqual(comprension.PAPEL, "rapido")
        self.assertIn("mapache", comprension.SISTEMA)
        self.assertIn("no lo", comprension.SISTEMA)


class Propuestas(unittest.TestCase):
    def setUp(self):
        self.carpeta = Path(tempfile.mkdtemp(prefix="apr-ref-"))
        tramos = [{"inicio": 0.0, "fin": 9.0, "hablante": "narrador",
                   "texto": "Un chico miedoso espía a su niñera y se lleva una sorpresa. Por eso hoy, La Niñera."},
                  {"inicio": 9.0, "fin": 20.0, "hablante": "narrador",
                   "texto": "La película empieza con Cole. Quiere salir, pero su madre no lo deja."},
                  {"inicio": 20.0, "fin": 30.0, "hablante": "narrador",
                   "texto": "Al día siguiente va a la escuela. ¿En serio, papá? Pero lo molestan otra vez."},
                  {"inicio": 30.0, "fin": 40.0, "hablante": "narrador",
                   "texto": "Más tarde llega la niñera. ¡Qué miedo! No me digas que va a abrir."},
                  {"inicio": 100.0, "fin": 110.0, "hablante": "narrador",
                   "texto": "Eso fue La Niñera. Coméntame qué película quieres ver."}]
        (self.carpeta / "palabras.json").write_text(json.dumps({"tramos": tramos}), encoding="utf-8")
        self.tomas = [{"n": i, "inicio": i * 1.5, "fin": (i + 1) * 1.5} for i in range(74)]
        self.narracion = {"gancho": {"segundos_hasta_la_historia": 9.0, "frase": "x"},
                          "resumen": {"palabras_por_minuto": 210}}

    def test_propuestas_concretas_y_medidas(self):
        p = reglas_referencia.proponer(self.carpeta, "todo", self.tomas, [vista(i) for i in range(74)],
                                       self.narracion, 111.0)
        tipos = [x["tipo"] for x in p]
        self.assertEqual(tipos[0], "gancho")
        self.assertIn("anuncia el título", p[0]["tecnica"])
        self.assertIn("Un chico miedoso", p[0]["evidencia"])
        for t in ("narracion", "reacciones", "cierre", "ritmo"):
            self.assertIn(t, tipos)
        self.assertNotIn("avatar", tipos)
        tecnicas = [x["tecnica"] for x in p]
        self.assertFalse(any("Usar una pausa o un cambio de energía" in t for t in tecnicas))  # ya no hay plantilla fija
        self.assertTrue(all(x["estado"] == "pendiente" for x in p))
        self.assertEqual(json.loads((self.carpeta / "propuestas.json").read_text(encoding="utf-8")), p)

    def test_sin_avatar_si_la_vision_confundio_el_logo(self):
        vistas = [vista(i, "personaje_del_canal", "un perro animado") for i in range(5)]
        vistas[0]["corregido"] = "era la marca de agua del canal"
        p = reglas_referencia.proponer(self.carpeta, "todo", self.tomas, vistas, self.narracion, 111.0)
        self.assertNotIn("avatar", [x["tipo"] for x in p])

    def test_cierre_con_esto_fue_y_darle_like(self):
        # como en el 5.5: «Esto fue The Late Bloomer. no olviden darle like, comentar…»
        ruta = self.carpeta / "palabras.json"
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        datos["tramos"][-1]["texto"] = ("Esto fue The Late Bloomer. no olviden darle like, comentar sobre qué otras "
                                        "películas quieren ver, suscribirse y activar la campanita.")
        ruta.write_text(json.dumps(datos), encoding="utf-8")
        p = reglas_referencia.proponer(self.carpeta, "todo", self.tomas, [], self.narracion, 111.0)
        cierre = next(x for x in p if x["tipo"] == "cierre")
        self.assertIn("Esto fue", cierre["tecnica"])
        self.assertIn("campanita", cierre["tecnica"])

    def test_cierre_en_suspenso(self):
        # como en el 6.6: termina con un secreto, sin pedir like ni comentarios
        ruta = self.carpeta / "palabras.json"
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        datos["tramos"][-1]["texto"] = ("Lo que Tessa todavía no sabe es que él le oculta algo. Y ese secreto "
                                        "terminará cambiándolo absolutamente todo.")
        ruta.write_text(json.dumps(datos), encoding="utf-8")
        p = reglas_referencia.proponer(self.carpeta, "todo", self.tomas, [], self.narracion, 111.0)
        self.assertIn("intriga", next(x for x in p if x["tipo"] == "cierre")["tecnica"])

    def test_el_foco_filtra(self):
        p = reglas_referencia.proponer(self.carpeta, "narracion", self.tomas, [], self.narracion, 111.0)
        self.assertTrue(p)
        self.assertTrue(all(x["tipo"] in ("narracion", "reacciones", "cierre") for x in p))


if __name__ == "__main__":
    unittest.main()
