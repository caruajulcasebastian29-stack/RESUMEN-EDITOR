"""Pruebas de la fase 2 (aprender y entender la película): ficha, reglas, alineación y comparación.

Usan videos sintéticos hechos con FFmpeg: no dependen de ninguna película real.
Correr con: python -m unittest -v pruebas.test_fase2
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

_DATOS = tempfile.mkdtemp(prefix="fase2-datos-")
os.environ["RESUMEN_EDITOR_DATOS"] = _DATOS

from resumen_editor.cerebro import alinear, comparar, ficha, reglas  # noqa: E402

reglas.ARCHIVO = Path(_DATOS) / "memoria" / "reglas.json"


def ffmpeg(*args):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr)


MAPA = {
    "pelicula": {"titulo_probable": "Prueba", "premisa": "Ana busca a Beto.", "genero": "drama", "final": "Se encuentran."},
    "personajes": [{"nombre": "Ana", "aspecto": "pelo corto", "papel": "protagonista"},
                   {"nombre": "Beto", "aspecto": "barba", "papel": "secundario"}],
    "hechos": [
        {"id": 1, "inicio": 0, "fin": 10, "que_pasa": "Ana sale de casa", "personajes": ["Ana"], "importancia": 3,
         "tomas": [1, 2], "imagen_coincide": True, "emocion": "calma"},
        {"id": 2, "inicio": 10, "fin": 20, "que_pasa": "Ana toca el piano", "personajes": ["Ana"], "importancia": 5,
         "tomas": [3], "imagen_coincide": False, "emocion": "ternura"},
        {"id": 3, "inicio": 30, "fin": 40, "que_pasa": "Beto llega", "personajes": ["Beto"], "importancia": 4,
         "tomas": [], "imagen_coincide": True, "emocion": "sorpresa"},
    ],
}
PALABRAS = {"tramos": [{"inicio": 0, "fin": 9, "texto": "Ana sale de casa."},
                       {"inicio": 10, "fin": 19, "texto": "Toca el piano."},
                       {"inicio": 30, "fin": 39, "texto": "Días después, Beto llega."}]}


class Ficha(unittest.TestCase):
    def setUp(self):
        self.f = ficha.construir(MAPA, PALABRAS, [], 45.0)

    def test_evidencia_en_todo(self):
        for col in ("hechos", "escenas", "saltos", "sin_dialogo"):
            for x in self.f[col]:
                self.assertTrue(x["evidencia"], f"{col} sin evidencia")
        self.assertEqual(self.f["saltos"][0]["frase"].lower(), "días después")
        self.assertEqual([(m["inicio"], m["fin"]) for m in self.f["sin_dialogo"]], [(19.0, 30.0), (39.0, 45.0)])

    def test_escenas_cortan_en_salto_y_cambio_de_personajes(self):
        self.assertEqual([e["hechos"] for e in self.f["escenas"]], [[1, 2], [3]])

    def test_revisar_encuentra_problemas(self):
        tipos = {a["tipo"] for a in ficha.revisar(self.f)}
        self.assertIn("clave_imagen_no_coincide", tipos)   # hecho 2
        self.assertIn("clave_sin_imagen", tipos)           # hecho 3

    def test_corregir_guarda_historial_y_se_puede_deshacer(self):
        with self.assertRaises(ValueError):
            ficha.corregir(self.f, "hechos", 3, "personajes", ["Ana"], {}, "sin prueba")
        with self.assertRaises(ValueError):
            ficha.corregir(self.f, "hechos", 3, "personajes", ["Ana"], {"inicio": 50, "fin": 60}, "fuera del video")
        e = ficha.corregir(self.f, "hechos", 3, "personajes", ["Ana", "Beto"], {"inicio": 31, "fin": 33},
                           "en la toma se ve a Ana abriendo la puerta")
        self.assertEqual(e["antes"], ["Beto"])
        self.assertEqual(self.f["version"], 2)
        ficha.deshacer(self.f, 2)
        self.assertEqual(self.f["hechos"][2]["personajes"], ["Beto"])
        self.assertEqual(self.f["version"], 3)
        self.assertEqual(len(self.f["historial"]), 2)

    def test_guardar_y_leer(self):
        with tempfile.TemporaryDirectory() as d:
            ficha.guardar(Path(d), self.f)
            self.assertEqual(ficha.leer(Path(d))["hechos"][1]["que_pasa"], "Ana toca el piano")
            self.assertIn("Saltos de tiempo", ficha.resumen_para_guion(self.f))


class Reglas(unittest.TestCase):
    def setUp(self):
        if reglas.ARCHIVO.exists():
            reglas.ARCHIVO.unlink()

    def test_se_activa_con_tres_peliculas_distintas(self):
        r = reglas.proponer("accion_con_objeto", "la voz nombra un objeto", "mostrar el objeto en esa palabra",
                            {"pelicula": "A", "segundo": 12})
        for _ in range(5):  # repetir en la misma película no cuenta como cinco pruebas
            self.assertEqual(reglas.registrar(r, "A", True), "a_prueba")
        self.assertEqual(reglas.registrar(r, "B", True), "a_prueba")
        self.assertEqual(reglas.registrar(r, "C", True), "activa")
        self.assertEqual(len(reglas.vigentes("accion_con_objeto")), 1)
        self.assertIn("mostrar el objeto", reglas.para_guion())

    def test_se_retira_si_falla_seguido(self):
        r = reglas.proponer("susto", "hay un susto", "cortar rápido", {"pelicula": "A"})
        for p in "ABC":
            reglas.registrar(r, p, False)
        self.assertEqual(reglas.todas()[0]["estado"], "retirada")

    def test_decision_de_jhon_y_por_pelicula(self):
        r = reglas.proponer("despedida", "una despedida", "dejar respirar la escena", {"pelicula": "A"})
        self.assertEqual(reglas.decision_jhon(r, True), "activa")
        reglas.decision_jhon(r, False, pelicula="X", motivo="aquí no")
        self.assertEqual(reglas.vigentes(pelicula="X"), [])
        self.assertEqual(len(reglas.vigentes(pelicula="Y")), 1)
        with self.assertRaises(ValueError):
            reglas.proponer("inventado", "a", "b", {})


class AlinearYComparar(unittest.TestCase):
    """Película sintética de 6 partes distintas (10 s cada una) y dos resúmenes hechos con sus partes."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp(prefix="fase2-video-"))
        fuentes = ["testsrc2=s=320x180:r=25:d=10", "mandelbrot=s=320x180:r=25",
                   "life=s=320x180:r=25:mold=10:ratio=0.3", "cellauto=s=320x180:r=25:rule=110",
                   "testsrc=s=320x180:r=25:d=10", "mandelbrot=s=320x180:r=25:start_scale=0.5:end_scale=0.05"]
        args, partes = [], []
        for i, f in enumerate(fuentes):
            args += ["-f", "lavfi", "-i", f]
            partes.append(f"[{i}]trim=0:10,setpts=PTS-STARTPTS[p{i}]")
        cls.peli = cls.dir / "peli.mp4"
        ffmpeg(*args, "-filter_complex", ";".join(partes) + ";" + "".join(f"[p{i}]" for i in range(6))
               + "concat=n=6:v=1[v]", "-map", "[v]", "-c:v", "libx264", "-pix_fmt", "yuv420p", cls.peli)

        def resumen(nombre, filtros):
            destino = cls.dir / nombre
            cadena = ";".join(f"[0]{f}[s{i}]" if f != "color" else f"[1]setpts=PTS-STARTPTS[s{i}]"
                              for i, f in enumerate(filtros))
            ffmpeg("-i", cls.peli, "-f", "lavfi", "-i", "color=c=yellow:s=320x180:r=25:d=2", "-filter_complex",
                   cadena + ";" + "".join(f"[s{i}]" for i in range(len(filtros))) + f"concat=n={len(filtros)}:v=1[v]",
                   "-map", "[v]", "-c:v", "libx264", "-pix_fmt", "yuv420p", destino)
            return destino

        # canal: parte 3 (22-26), parte 2 espejada (10-14), tarjeta propia, parte 5 acercada (45-49)
        cls.canal = resumen("canal.mp4", ["trim=22:26,setpts=PTS-STARTPTS", "trim=10:14,setpts=PTS-STARTPTS,hflip",
                                          "color", "trim=45:49,setpts=PTS-STARTPTS,crop=iw*0.9:ih*0.9,scale=320:180"])
        # nuestro: parte 3 igual, se salta la 2, y usa mucho de la 1 (0-9) que el canal no usó
        cls.nuestro = resumen("nuestro.mp4", ["trim=22:26,setpts=PTS-STARTPTS", "trim=0:9,setpts=PTS-STARTPTS",
                                              "trim=45:49,setpts=PTS-STARTPTS"])
        cls.cache = cls.dir / "peli.npz"
        cls.al_canal = alinear.alinear(cls.canal, cls.peli, cache=cls.cache)
        cls.al_nuestro = alinear.alinear(cls.nuestro, cls.peli, cache=cls.cache)

    def test_alinea_normal_espejo_tarjeta_y_zoom(self):
        t = self.al_canal["tramos"]
        self.assertEqual([x["tipo"] for x in t], ["pelicula", "pelicula", "no_pelicula", "pelicula"])
        self.assertAlmostEqual(t[0]["pelicula_inicio"], 22.0, delta=0.6)
        self.assertTrue(t[1]["espejado"])
        self.assertAlmostEqual(t[1]["pelicula_inicio"], 10.0, delta=0.6)
        self.assertAlmostEqual(t[3]["pelicula_inicio"], 45.0, delta=0.6)
        self.assertTrue(self.cache.exists())

    def test_compara_y_retroalimenta(self):
        f = {"tiempo": "pelicula", "hechos": [{"id": 1, "inicio": 22, "fin": 26, "que_pasa": "algo", "importancia": 5}]}
        inf = comparar.comparar(self.al_canal, self.al_nuestro, f)
        self.assertEqual(inf["estado"], "aprobado")
        self.assertEqual(len(inf["faltan"]), 1)                       # nos falta la parte 2 (10-14)
        self.assertAlmostEqual(inf["faltan"][0]["pelicula_inicio"], 10.0, delta=0.6)
        self.assertEqual(len(inf["sobran"]), 1)                       # nos sobra la parte 1 (0-9)
        self.assertEqual(inf["faltan_claves"], [])                    # el canal le dio solo 4 s: no es clave
        if reglas.ARCHIVO.exists():
            reglas.ARCHIVO.unlink()
        r = reglas.proponer("general", "una escena tiene acción visible", "darle al menos 3 s", {"pelicula": "sint"})
        hechas = comparar.retroalimentar(inf, [{"regla": r, "pelicula_inicio": 22, "pelicula_fin": 26},
                                               {"regla": r, "pelicula_inicio": 0, "pelicula_fin": 9}], "sint")
        self.assertEqual([h["acierto"] for h in hechas], [True, False])

    def test_sin_evidencia_queda_indeterminado_y_no_toca_reglas(self):
        vacio = {"tramos": [], "duracion_resumen": 10, "duracion_pelicula": 60, "porcentaje_pelicula": 0.0}
        f = {"tiempo": "pelicula", "hechos": []}
        inf = comparar.comparar(vacio, vacio, f)
        self.assertEqual(inf["estado"], "indeterminado")
        self.assertIsNone(inf["aprobado"])
        self.assertTrue(inf["motivos_indeterminado"])
        self.assertEqual(comparar.retroalimentar(inf, [{"regla": "x", "pelicula_inicio": 0, "pelicula_fin": 9}], "s"), [])
        sin_ficha = comparar.comparar(self.al_canal, self.al_nuestro)
        self.assertEqual(sin_ficha["estado"], "indeterminado")

    def test_hecho_clave_corto_perdido_reprueba(self):
        # el canal le dio solo 4 s a 10-14 (no cuenta como clave por tiempo), pero la ficha lo marca clave
        f = {"tiempo": "pelicula", "hechos": [{"id": 7, "inicio": 10, "fin": 14.5, "que_pasa": "la carta", "importancia": 5}]}
        inf = comparar.comparar(self.al_canal, self.al_nuestro, f)
        self.assertEqual(inf["faltan_claves"], [])
        self.assertEqual([h["id"] for h in inf["hechos_clave_faltan"]], [7])
        self.assertEqual(inf["estado"], "reprobado")
        self.assertFalse(inf["aprobado"])

    def test_ficha_en_tiempo_del_resumen_se_pasa_a_la_pelicula(self):
        # ficha armada sobre nuestro resumen: 0-4 s del resumen son 22-26 s de la película
        f = {"hechos": [{"id": 1, "inicio": 0.5, "fin": 3.5, "que_pasa": "x", "importancia": 5},
                        {"id": 2, "inicio": 30, "fin": 40, "que_pasa": "fuera", "importancia": 5}]}
        hs = comparar.hechos_en_pelicula(f, self.al_nuestro)
        self.assertAlmostEqual(hs[0]["tramos"][0][0], 22.5, delta=0.6)
        self.assertEqual(hs[1]["tramos"], [])
        inf = comparar.comparar(self.al_canal, self.al_nuestro, f, self.al_nuestro)
        self.assertEqual(inf["estado"], "indeterminado")             # el hecho 2 no se pudo ubicar
        self.assertEqual([h["id"] for h in inf["hechos_clave_sin_ubicar"]], [2])

    def test_cache_no_sirve_para_otra_pelicula_ni_sin_pelicula(self):
        cache = self.dir / "otra.npz"
        clip = self.dir / "clip.mp4"
        ffmpeg("-i", self.peli, "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", clip)
        mismo = alinear.alinear(clip, clip, cache=cache)
        self.assertGreater(mismo["porcentaje_pelicula"], 90)
        with self.assertRaises(FileNotFoundError):
            alinear.alinear(clip, self.dir / "no-existe.mp4", cache=cache)
        otra = alinear.alinear(self.canal, self.peli, cache=cache)   # la caché era del clip: se rehace
        self.assertAlmostEqual(otra["duracion_pelicula"], self.al_canal["duracion_pelicula"], delta=0.6)
        self.assertEqual([x["tipo"] for x in otra["tramos"]], [x["tipo"] for x in self.al_canal["tramos"]])


if __name__ == "__main__":
    unittest.main()
