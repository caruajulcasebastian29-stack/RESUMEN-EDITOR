"""Mapa de sonido: qué sonido de la película dejar oír y dónde va música, ambiente o pausa.
Correr con: python -m unittest -v pruebas.test_mapa_sonido

Los tres fragmentos del plan de la partida, con datos sintéticos (sin modelos):
  1. diálogo con un remate,
  2. acción muda con suspenso,
  3. escena donde el audio original importa (un golpe fuerte).
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from resumen_editor.cerebro import mapa_sonido as M


def segundos(n, musica=None):
    return [{"t": float(t), "grupos": {}, "musica": musica(t) if musica else None, "habla": 0.0} for t in range(n)]


def fondo_con_golpe(ruta, dur, golpe_s, sr=16000):
    t = np.arange(int(dur * sr)) / sr
    a = 0.005 * np.sin(2 * np.pi * 120 * t)                       # ambiente bajo
    i = int(golpe_s * sr)
    a[i:i + int(0.4 * sr)] += 0.6 * np.exp(-np.arange(int(0.4 * sr)) / (0.08 * sr))  # golpe
    crudo = ruta.with_suffix(".f32")
    a.astype(np.float32).tofile(crudo)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", str(crudo),
                    str(ruta)], check=True)


class MapaSonido(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="mapa-sonido-"))

    def test_golpe_ubicado_con_el_fondo(self):
        # 3) el audio original importa: el modelo lo oye «entre 12 y 14 s», el fondo dice el instante exacto
        fondo = self.d / "fondo.wav"
        fondo_con_golpe(fondo, 30, 12.35)
        sonidos = {"eventos": [{"tipo": "golpe", "inicio": 12.0, "fin": 14.0, "fuerza": 0.55, "en_corte": True}],
                   "por_segundo": segundos(30)}
        r = M.armar(sonidos, None, 30.0, None, fondo)
        m = r["momentos"][0]
        self.assertAlmostEqual(m["inicio"], 12.35, delta=0.06)
        self.assertEqual(m["confianza"], "alta")
        self.assertGreaterEqual(m["evidencia"]["sube_db"], 6)
        self.assertTrue(r["fondo_medido"])

    def test_sin_fondo_la_evidencia_es_mas_debil(self):
        sonidos = {"eventos": [{"tipo": "golpe", "inicio": 12.0, "fin": 14.0, "fuerza": 0.3}], "por_segundo": []}
        r = M.armar(sonidos, None, 30.0)
        self.assertTrue(r["momentos"][0]["evidencia_insuficiente"])
        self.assertTrue(any("fondo.wav" in a for a in r["avisos"]))

    def test_remate_de_dialogo_va_despues_de_la_voz(self):
        # 1) diálogo con remate: la frase del personaje se deja oír en una pausa propia, sin tapar al narrador
        palabras = {"tramos": [{"inicio": 20.0, "fin": 24.0, "hablante": "narrador", "texto": "Ella le pregunta…"},
                               {"inicio": 24.5, "fin": 25.6, "hablante": "voz_1", "texto": "¿En serio?"}]}
        r = M.armar({"eventos": [], "por_segundo": segundos(40)}, palabras, 40.0,
                    frases=[{"id": 1, "fuente": [20.0, 26.0], "fuentes": None, "pausa": False}])
        f = r["frases"][0]
        self.assertEqual(f["dejar_sonar"]["que"], "dialogo")
        self.assertEqual(f["dejar_sonar"]["colocar"], "despues_de_la_voz")
        self.assertAlmostEqual(f["pausa_despues_s"], 1.3, delta=0.01)

    def test_groseria_de_la_pelicula_no_se_usa_sin_escucharla(self):
        palabras = {"tramos": [{"inicio": 5.0, "fin": 6.5, "hablante": "voz_1", "texto": "Ja ja el pendejo"}]}
        r = M.armar({"eventos": [], "por_segundo": []}, palabras, 20.0,
                    frases=[{"id": 1, "fuente": [4.0, 8.0], "fuentes": None, "pausa": False}])
        self.assertTrue(r["momentos"][0]["evidencia_insuficiente"])
        self.assertIsNone(r["frases"][0]["dejar_sonar"])

    def test_suspenso_mudo_pide_ambiente_y_pausa(self):
        # 2) acción muda con suspenso: sin música en la película → ambiente y pausa antes del golpe
        mapa = {"hechos": [{"inicio": 0, "fin": 30, "emocion": "tensión", "importancia": 3},
                           {"inicio": 30, "fin": 60, "emocion": "risa", "importancia": 2}]}
        sonidos = {"eventos": [], "por_segundo": segundos(60, musica=lambda t: "graciosa" if t >= 32 else None)}
        r = M.armar(sonidos, None, 60.0, mapa)
        e1, e2 = r["escenas"]
        self.assertEqual(e1["fondo"], "ambiente")
        self.assertTrue(e1["pausa_antes_del_golpe"])
        self.assertEqual(e2["fondo"], "musica_original")
        self.assertEqual(e2["animo"], "graciosa")

    def test_gancho_no_adelanta_la_revelacion(self):
        mapa = {"hechos": [{"inicio": 0, "fin": 70, "emocion": "drama", "importancia": 3},
                           {"inicio": 70, "fin": 100, "emocion": "tensión", "importancia": 5}]}
        sonidos = {"eventos": [{"tipo": "disparo_o_explosion", "inicio": 80.0, "fin": 82.0, "fuerza": 0.7}],
                   "por_segundo": []}
        frases = [{"id": 1, "fuente": [0, 5], "fuentes": [[0, 5], [79, 83]], "pausa": False},   # gancho
                  {"id": 9, "fuente": [79, 83], "fuentes": None, "pausa": False}]               # su momento
        r = M.armar(sonidos, None, 100.0, mapa, frases=frases)
        gancho, propia = r["frases"]
        self.assertIsNone(gancho["dejar_sonar"])
        self.assertIn("revelación", gancho["descartados"][0]["motivo"])
        self.assertEqual(propia["dejar_sonar"]["que"], "disparo_o_explosion")

    def test_sin_mapa_la_escena_queda_con_evidencia_insuficiente(self):
        r = M.armar({"eventos": [], "por_segundo": []}, None, 65.0)
        self.assertEqual(len(r["escenas"]), 3)
        self.assertTrue(all(e["evidencia_insuficiente"] for e in r["escenas"]))

    def test_pausa_del_guion_se_respeta(self):
        r = M.armar({"eventos": [], "por_segundo": []}, None, 30.0,
                    frases=[{"id": 4, "fuente": [5, 9], "fuentes": None, "pausa": True}])
        self.assertEqual(r["frases"][0]["pausa_despues_s"], 1.0)

    def test_propuesta_en_el_formato_de_la_mezcla(self):
        mapa = {"hechos": [{"inicio": 0, "fin": 30, "emocion": "tensión", "importancia": 3}]}
        fondo = self.d / "fondo.wav"
        fondo_con_golpe(fondo, 30, 12.35)
        sonidos = {"eventos": [{"tipo": "golpe", "inicio": 12.0, "fin": 14.0, "fuerza": 0.55},
                               {"tipo": "animal", "inicio": 20.0, "fin": 22.0, "fuerza": 0.2}],
                   "por_segundo": segundos(30)}
        r = M.armar(sonidos, None, 30.0, mapa, fondo)
        p = M.a_propuesta(r, "abc")
        self.assertEqual((p["version"], p["huella"]), (1, "abc"))
        ids = [e["id"] for e in p["eventos"]]
        self.assertEqual(len(ids), len(set(ids)))
        for e in p["eventos"]:
            self.assertIn(e["pista"], ("original", "ambiente", "musica", "pausa"))
            self.assertIn(e["estado"], ("por_confirmar", "usar", "omitir"))
            self.assertLess(e["inicio"], e["fin"])
        por_pista = {e["pista"]: e for e in p["eventos"]}
        self.assertEqual(por_pista["ambiente"]["inicio"], 0.0)
        self.assertAlmostEqual(por_pista["pausa"]["fin"], 12.35, delta=0.06)  # silencio justo antes del golpe
        animal = next(e for e in p["eventos"] if "animal" in e["id"])
        self.assertEqual(animal["estado"], "omitir")  # evidencia insuficiente: se escucha antes

    def test_propuesta_de_labs_pasa_al_tiempo_de_la_pelicula(self):
        clips = [{"inicio": 0.0, "fin": 10.0, "pelicula": [500.0, 510.0], "congelado": False},
                 {"inicio": 10.0, "fin": 20.0, "pelicula": [900.0, 910.0], "congelado": False}]
        sonidos = {"eventos": [{"tipo": "golpe", "inicio": 12.0, "fin": 14.0, "fuerza": 0.6}], "por_segundo": []}
        p = M.a_propuesta(M.armar(sonidos, None, 20.0), "h", clips)
        e = p["eventos"][0]
        self.assertEqual((e["inicio"], e["fin"]), (902.0, 904.0))

    # ---- revisión de Codex del PR #10 (casos reproducibles)
    def test_grito_se_mide_en_la_pista_de_voces(self):
        # 3) etiqueta de grito a 12–14 s y un golpe SOLO en el fondo a 13,5 s: no es el grito
        fondo, voz = self.d / "fondo.wav", self.d / "voz.wav"
        fondo_con_golpe(fondo, 30, 13.5)
        fondo_con_golpe(voz, 30, 12.6)
        sonidos = {"eventos": [{"tipo": "grito", "inicio": 12.0, "fin": 14.0, "fuerza": 0.6}], "por_segundo": []}
        m = M.armar(sonidos, None, 30.0, None, fondo, voz=voz)["momentos"][0]
        self.assertEqual(m["pista"], "voz")
        self.assertAlmostEqual(m["inicio"], 12.6, delta=0.06)       # el pico de la voz, no el golpe del fondo
        self.assertEqual(m["evidencia"]["fuente"], "voz.wav")
        sin_voz = M.armar(sonidos, None, 30.0, None, fondo)["momentos"][0]
        self.assertNotEqual(sin_voz["inicio"], 13.5)                  # no se atribuye el golpe del fondo
        self.assertTrue(sin_voz["evidencia_insuficiente"])           # se escucha antes de usarlo

    def test_grito_con_el_narrador_encima_no_se_mide(self):
        # en un proyecto voz.wav también trae al narrador: su sílaba no debe pasar por el grito
        voz = self.d / "voz.wav"
        fondo_con_golpe(voz, 30, 12.6)
        palabras = {"tramos": [{"inicio": 11.0, "fin": 15.0, "hablante": "narrador", "texto": "Y entonces…"}]}
        sonidos = {"eventos": [{"tipo": "grito", "inicio": 12.0, "fin": 14.0, "fuerza": 0.8}], "por_segundo": []}
        m = M.armar(sonidos, palabras, 30.0, voz=voz)["momentos"][0]
        self.assertTrue(m["evidencia_insuficiente"])
        self.assertIn("narrador", m["aviso"])

    def test_gancho_marcado_con_una_sola_fuente(self):
        # 4) el guionista marca gancho con una sola fuente: tampoco adelanta la revelación
        mapa = {"hechos": [{"inicio": 0, "fin": 70, "emocion": "drama", "importancia": 3},
                           {"inicio": 70, "fin": 100, "emocion": "tensión", "importancia": 5}]}
        sonidos = {"eventos": [{"tipo": "disparo_o_explosion", "inicio": 80.0, "fin": 82.0, "fuerza": 0.7}],
                   "por_segundo": []}
        r = M.armar(sonidos, None, 100.0, mapa,
                    frases=[{"id": 1, "fuente": [79, 83], "fuentes": None, "pausa": False, "gancho": True}])
        self.assertIsNone(r["frases"][0]["dejar_sonar"])
        self.assertIn("revelación", r["frases"][0]["descartados"][0]["motivo"])

    def test_sin_escuchar_no_se_afirma_que_no_hay_musica(self):
        # 5) escena de tensión sin análisis acústico: ni ambiente ni pausa, y evidencia insuficiente
        mapa = {"hechos": [{"inicio": 0, "fin": 30, "emocion": "tensión", "importancia": 3}]}
        e = M.armar({"eventos": [], "por_segundo": []}, None, 30.0, mapa)["escenas"][0]
        self.assertTrue(e["evidencia_insuficiente"])
        self.assertNotEqual(e["fondo"], "ambiente")
        self.assertFalse(e.get("pausa_antes_del_golpe"))
        self.assertEqual(e["cobertura"], 0.0)

    def test_detener_conserva_el_ultimo_mapa(self):
        # 6) «Detener» durante la escucha: se propaga y el mapa anterior queda intacto
        from resumen_editor.cerebro import sonidos as S
        from resumen_editor.proyecto import Cancelado
        ent = self.d / "entender"
        ent.mkdir()
        (ent / "tomas.json").write_text('{"tomas": [{"inicio": 0, "fin": 30}]}', encoding="utf-8")
        (ent / "musica.wav").write_bytes(b"x")
        previo = self.d / "mapa_sonido.json"
        previo.write_bytes(b'{"version": 1, "momentos": []}')
        antes = previo.read_bytes()
        original = S.analizar

        def detener(*a, **k):
            raise Cancelado()
        S.analizar = detener
        try:
            with self.assertRaises(Cancelado):
                M.para_proyecto(self.d)
        finally:
            S.analizar = original
        self.assertEqual(previo.read_bytes(), antes)
        self.assertFalse((ent / "sonido-propuesto.json").exists())

    def test_labs_que_cruza_un_empalme_queda_en_dos_tramos(self):
        # 2) 0–20 s del resumen = 120–140 s de la película; un sonido que cruza el empalme no se estira
        clips = [{"inicio": 0.0, "fin": 10.0, "pelicula": [120.0, 130.0], "congelado": False},
                 {"inicio": 10.0, "fin": 20.0, "pelicula": [400.0, 410.0], "congelado": False}]
        uno = M.a_propuesta(M.armar({"eventos": [{"tipo": "golpe", "inicio": 5.0, "fin": 6.0, "fuerza": 0.6}],
                                     "por_segundo": []}, None, 20.0), "h", clips)["eventos"][0]
        self.assertEqual((uno["inicio"], uno["fin"]), (125.0, 126.0))
        dos = M.a_propuesta(M.armar({"eventos": [{"tipo": "golpe", "inicio": 9.0, "fin": 11.0, "fuerza": 0.6}],
                                     "por_segundo": []}, None, 20.0), "h", clips)["eventos"]
        self.assertEqual([(e["inicio"], e["fin"]) for e in dos], [(129.0, 130.0), (400.0, 401.0)])
        self.assertEqual(len({e["id"] for e in dos}), 2)

    def test_sonido_elegido_lleva_su_frase(self):
        palabras = {"tramos": [{"inicio": 24.5, "fin": 25.6, "hablante": "voz_1", "texto": "¿En serio?"}]}
        r = M.armar({"eventos": [], "por_segundo": []}, palabras, 40.0,
                    frases=[{"id": 7, "fuente": [20.0, 26.0], "fuentes": None, "pausa": False}])
        e = M.a_propuesta(r, "h")["eventos"][0]
        self.assertEqual((e["frase"], e["colocar"], e["pista_pelicula"]), (7, "despues_de_la_voz", "voz"))


if __name__ == "__main__":
    unittest.main()
