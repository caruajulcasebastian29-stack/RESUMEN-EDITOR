"""Voz final (Fish Audio): ubicar cada frase del guion dentro de una sola grabación.
Correr con: python -m unittest -v pruebas.test_voz_final

No hace falta Whisper: el audio es sintético (tonos donde hay voz, silencio en las pausas) y la
transcripción de cada tramo se pasa ya hecha, como la devolvería Whisper.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from resumen_editor.cerebro import voz_final as V

GUION = [{"id": 1, "hablado": "Nuestra historia comienza con Tessa Young."},
         {"id": 2, "hablado": "Siempre saca buenas notas y nunca se mete en problemas."},
         {"id": 3, "hablado": "Pero todo cambia cuando entra a la universidad."},
         {"id": 4, "hablado": "Allí conoce a Hardin, un chico que es todo lo contrario a ella."}]


def grabar(tramos, pausas, ruta):
    """tramos: segundos de «voz» de cada trozo; pausas: silencio antes de cada trozo."""
    sr = 16000
    partes, t, tiempos = [], 0.0, []
    for dur, p in zip(tramos, pausas):
        partes.append(np.zeros(int(p * sr), np.float32))
        t += p
        n = int(dur * sr)
        partes.append((0.3 * np.sin(2 * np.pi * 220 * np.arange(n) / sr)).astype(np.float32))
        tiempos.append([round(t, 3), round(t + dur, 3)])
        t += dur
    partes.append(np.zeros(int(0.4 * sr), np.float32))
    crudo = ruta.with_suffix(".f32")
    np.concatenate(partes).tofile(crudo)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", str(crudo),
                    str(ruta)], check=True)
    return tiempos


class VozFinal(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="vozfinal-"))

    def test_cada_frase_en_su_lugar_y_la_pausa_se_respeta(self):
        wav = self.d / "voz.wav"
        tiempos = grabar([2.5, 3.0, 2.6, 3.4], [0.4, 0.5, 0.3, 0.6], wav)
        r = V.alinear(wav, GUION, transcripcion=(tiempos, [g["hablado"] for g in GUION]))
        self.assertEqual(r["resumen"], {"ok": 4, "revisar": 0, "falta": 0})
        for x, (ini, fin) in zip(r["frases"], tiempos):
            self.assertAlmostEqual(x["inicio"], ini, delta=0.05)
            self.assertAlmostEqual(x["fin"], fin, delta=0.05)
        # el corte cae dentro de la pausa, no sobre la voz
        self.assertTrue(tiempos[0][1] <= r["frases"][0]["corte_despues"] <= tiempos[1][0])
        self.assertAlmostEqual(r["frases"][0]["pausa_despues"], 0.5, delta=0.05)

    def test_dos_frases_en_un_mismo_tramo_se_parten_en_la_pausa(self):
        # Whisper recibió las frases 2 y 3 juntas (tramo con una pausa corta en medio)
        wav = self.d / "voz.wav"
        tiempos = grabar([2.5, 3.0, 2.6, 3.4], [0.4, 0.5, 0.2, 0.6], wav)
        trozos = [tiempos[0], [tiempos[1][0], tiempos[2][1]], tiempos[3]]
        textos = [GUION[0]["hablado"], GUION[1]["hablado"] + " " + GUION[2]["hablado"], GUION[3]["hablado"]]
        r = V.alinear(wav, GUION, transcripcion=(trozos, textos))
        self.assertAlmostEqual(r["frases"][1]["fin"], tiempos[1][1], delta=0.05)
        self.assertAlmostEqual(r["frases"][2]["inicio"], tiempos[2][0], delta=0.05)

    def test_falta_una_frase_y_otra_se_repite(self):
        wav = self.d / "voz.wav"
        tiempos = grabar([2.5, 3.0, 3.0, 3.4], [0.4, 0.5, 0.8, 0.6], wav)  # 1, 2, 2 otra vez, 4 (falta la 3)
        textos = [GUION[0]["hablado"], GUION[1]["hablado"], GUION[1]["hablado"], GUION[3]["hablado"]]
        r = V.alinear(wav, GUION, transcripcion=(tiempos, textos))
        estado = {x["id"]: x["estado"] for x in r["frases"]}
        self.assertEqual(estado[3], "falta")
        self.assertEqual(estado[2], "revisar")
        self.assertEqual(r["sobrantes"][0]["repite"], 2)
        # la frase 2 usa la primera lectura y su corte no se mete en la repetición
        self.assertLessEqual(r["frases"][1]["corte_despues"], tiempos[2][0])

    def test_frase_leida_distinta_queda_para_revisar(self):
        wav = self.d / "voz.wav"
        tiempos = grabar([2.5, 3.0, 2.6, 3.4], [0.4, 0.5, 0.3, 0.6], wav)
        textos = [g["hablado"] for g in GUION]
        textos[1] = "Siempre saca buenas notas."
        r = V.alinear(wav, GUION, transcripcion=(tiempos, textos))
        self.assertEqual(r["frases"][1]["estado"], "revisar")
        self.assertIn("problemas", r["frases"][1]["avisos"][0])

    def test_nombres_mal_oidos_cuentan_igual(self):
        wav = self.d / "voz.wav"
        tiempos = grabar([2.5, 3.0, 2.6, 3.4], [0.4, 0.5, 0.3, 0.6], wav)
        textos = [g["hablado"] for g in GUION]
        textos[3] = "Allí conoce a Harding, un chico que es todo lo contrario a ella."
        r = V.alinear(wav, GUION, transcripcion=(tiempos, textos))
        self.assertEqual(r["frases"][3]["estado"], "ok")

    def test_cortar_un_wav_por_frase(self):
        wav = self.d / "voz.wav"
        tiempos = grabar([2.5, 3.0, 2.6, 3.4], [0.4, 0.5, 0.3, 0.6], wav)
        r = V.alinear(wav, GUION, transcripcion=(tiempos, [g["hablado"] for g in GUION]))
        hechos = V.cortar(wav, r, self.d / "voz")
        self.assertEqual([p.name for p in hechos], ["001.wav", "002.wav", "003.wav", "004.wav"])
        # si la grabación cambia, no se corta con tiempos viejos
        grabar([1.0], [0.2], wav)
        with self.assertRaises(ValueError):
            V.cortar(wav, r, self.d / "voz")

    def test_marcas_del_guion_no_cuentan_como_palabras(self):
        self.assertEqual(V.normal("[rata] ¡Qué niña tan rara! [gesto: burla]"), ["que", "niña", "tan", "rara"])

    # ---- casos de la revisión de Codex (PR #7) ----
    def _dos(self, guion, textos, pausas=(0.4, 0.5)):
        wav = self.d / "voz.wav"
        tiempos = grabar([2.6] * len(textos), list(pausas) + [0.5] * (len(textos) - len(pausas)), wav)
        frases = [{"id": i + 1, "hablado": t} for i, t in enumerate(guion)]
        return V.alinear(wav, frases, transcripcion=(tiempos, textos)), tiempos

    def test_negacion_perdida_va_a_revisar(self):
        r, _ = self._dos(["El guardia no abrió la puerta después del incendio.", "Todos corren."],
                         ["El guardia abrió la puerta después del incendio.", "Todos corren."])
        self.assertEqual(r["frases"][0]["estado"], "revisar")
        self.assertTrue(any("«no»" in a for a in r["frases"][0]["avisos"]))

    def test_negacion_anadida_va_a_revisar(self):
        r, _ = self._dos(["El guardia abrió la puerta después del incendio.", "Todos corren."],
                         ["El guardia no abrió la puerta después del incendio.", "Todos corren."])
        self.assertEqual(r["frases"][0]["estado"], "revisar")

    def test_verbo_cambiado_va_a_revisar(self):
        r, _ = self._dos(["Ana salva al niño del río.", "Todos aplauden."],
                         ["Ana salta al niño del río.", "Todos aplauden."])
        self.assertEqual(r["frases"][0]["estado"], "revisar")
        self.assertTrue(any("«salta»" in a and "«salva»" in a for a in r["frases"][0]["avisos"]))
        self.assertLess(r["frases"][0]["cobertura"], 1.0)

    def test_repeticion_de_dos_palabras_se_detecta(self):
        wav = self.d / "voz.wav"
        tiempos = grabar([1.2, 1.2, 2.0], [0.4, 0.5, 0.5], wav)
        frases = [{"id": 1, "hablado": "Vamos ahora."}, {"id": 2, "hablado": "Mira esa puerta."}]
        r = V.alinear(wav, frases, transcripcion=(tiempos, ["Vamos ahora.", "Vamos ahora.", "Mira esa puerta."]))
        self.assertEqual(r["frases"][0]["estado"], "revisar")
        self.assertEqual(r["sobrantes"][0]["repite"], 1)
        # la lectura que se usa no arrastra la otra: el corte deja fuera la repetición
        x, sb = r["frases"][0], r["sobrantes"][0]
        self.assertTrue(x["corte_despues"] <= sb["inicio"] or x["corte_antes"] >= sb["fin"])

    def test_repeticion_escrita_en_el_guion_no_avisa(self):
        wav = self.d / "voz.wav"
        tiempos = grabar([1.2, 1.2, 2.0], [0.4, 0.5, 0.5], wav)
        frases = [{"id": 1, "hablado": "Vamos ahora."}, {"id": 2, "hablado": "Vamos ahora."},
                  {"id": 3, "hablado": "Mira esa puerta."}]
        r = V.alinear(wav, frases, transcripcion=(tiempos, ["Vamos ahora.", "Vamos ahora.", "Mira esa puerta."]))
        self.assertEqual(r["resumen"], {"ok": 3, "revisar": 0, "falta": 0})
        self.assertEqual(r["sobrantes"], [])

    def test_pausa_de_80_ms_sirve_para_cortar(self):
        # dos frases correctas dentro de una misma transcripción, con 80 ms de silencio real entre ellas
        wav = self.d / "voz.wav"
        tiempos = grabar([2.0, 2.6], [0.4, 0.08], wav)
        frases = [{"id": 1, "hablado": "Siempre saca buenas notas."},
                  {"id": 2, "hablado": "Pero todo cambia cuando entra a la universidad."}]
        r = V.alinear(wav, frases, transcripcion=([[tiempos[0][0], tiempos[1][1]]],
                                                   [frases[0]["hablado"] + " " + frases[1]["hablado"]]))
        self.assertEqual(r["resumen"], {"ok": 2, "revisar": 0, "falta": 0})
        self.assertAlmostEqual(r["frases"][0]["fin"], tiempos[0][1], delta=0.03)
        self.assertAlmostEqual(r["frases"][1]["inicio"], tiempos[1][0], delta=0.03)

    def test_momento_imprescindible_pide_confirmacion(self):
        wav = self.d / "voz.wav"
        tiempos = grabar([2.5, 3.0], [0.4, 0.5], wav)
        frases = [{"id": 1, "hablado": GUION[0]["hablado"]},
                  {"id": 2, "hablado": GUION[1]["hablado"], "ancla": {"inicio": 10, "fin": 11, "voz": 1.0},
                   "dur_provisional": 2.0}]
        r = V.alinear(wav, frases, transcripcion=(tiempos, [f["hablado"] for f in frases]))
        x = r["frases"][1]
        self.assertEqual(x["estado"], "revisar")
        self.assertAlmostEqual(x["ancla_sugerida"], (tiempos[1][0] + tiempos[1][1]) / 2, delta=0.05)
        self.assertEqual(r["tiempos_palabra"], "estimados")

    def test_cortar_no_toca_la_voz_provisional(self):
        wav = self.d / "voz.wav"
        tiempos = grabar([2.5, 3.0, 2.6, 3.4], [0.4, 0.5, 0.3, 0.6], wav)
        provisional = self.d / "proyecto" / "voz"
        provisional.mkdir(parents=True)
        (provisional / "001.wav").write_bytes(b"provisional")
        antes = V.huella(provisional / "001.wav")
        r = V.alinear(wav, GUION, transcripcion=(tiempos, [g["hablado"] for g in GUION]))
        V.cortar(wav, r, self.d / "proyecto" / "voz_final" / "voz")
        self.assertEqual(V.huella(provisional / "001.wav"), antes)
        self.assertTrue((self.d / "proyecto" / "voz_final" / "voz" / "004.wav").is_file())


if __name__ == "__main__":
    unittest.main()
