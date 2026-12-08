"""Voz provisional del mapache (Kokoro «em_santa»).
Correr con: python -m unittest -v pruebas.test_voz_kokoro
"""
import os
import tempfile
import unittest

os.environ["RESUMEN_EDITOR_DATOS"] = tempfile.mkdtemp(prefix="voz-datos-")
os.environ.setdefault("RESUMEN_EDITOR_MODELOS", tempfile.mkdtemp(prefix="voz-modelos-"))

from resumen_editor import proyecto, voz  # noqa: E402
from resumen_editor.guion import Frase  # noqa: E402


def frase(texto, emocion="tranquilo", rata=False):
    return Frase(1, texto, (0.0, 1.0), hablado=texto, emocion=emocion, rata=rata)


class VozKokoro(unittest.TestCase):
    def test_es_el_motor_por_defecto(self):
        self.assertEqual(proyecto.ajustes()["motor_voz"], "kokoro")
        self.assertIsInstance(proyecto.Proyecto.__new__(proyecto.Proyecto)._motor_voz(), voz.VozKokoro)

    def test_el_estallido_va_mas_lento_y_mas_fuerte_que_la_calma(self):
        calma = voz.VozKokoro.ajustes_trozos(frase("Dale, pues. Todo empieza con Mike."))
        estallido = voz.VozKokoro.ajustes_trozos(frase("¡Le quitan la casa! ¡Le quitan el carro!", "furioso", True))
        self.assertLess(max(v for _, v, _, _ in estallido), 1.2)  # medido: al estallar estira las vocales
        self.assertGreater(min(g for _, _, g, _ in estallido), max(g for _, _, g, _ in calma))
        ganancias = [g for _, _, g, _ in estallido]
        self.assertEqual(ganancias, sorted(ganancias))  # la lista sube de volumen

    def test_la_frustracion_se_va_calentando(self):
        trozos = voz.VozKokoro.ajustes_trozos(frase("No, no. ¿En serio? ¿Y qué hace? ¡Abre la puerta!", "frustrado"))
        velocidades = [v for _, v, _, _ in trozos]
        self.assertEqual(velocidades, sorted(velocidades))

    def test_respeta_los_limites(self):
        for emocion in ("tranquilo", "frustrado", "furioso", "groseria", "triste", "aburrido"):
            for _, v, g, p in voz.VozKokoro.ajustes_trozos(frase("¡Uno! ¡Dos! ¡Tres! ¡Cuatro! ¡Cinco! ¡Seis!", emocion)):
                self.assertTrue(0.75 <= v <= 1.6)
                self.assertTrue(0.5 <= g <= 1.4)
                self.assertGreaterEqual(p, 0.05)


if __name__ == "__main__":
    unittest.main()
