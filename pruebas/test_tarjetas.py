"""Tarjetas: título, rótulos de personajes y tarjetas de lugar o salto de tiempo.
Correr con: python -m unittest -v pruebas.test_tarjetas

Los tres fragmentos del plan de la partida:
  1. presentación de un personaje,
  2. salto de tiempo,
  3. escena con una acción protegida.
"""
import unittest

from resumen_editor.cerebro import tarjetas as T

MAPA = {"pelicula": {"titulo_probable": "Sex Ed"},
        "personajes": [{"nombre": "Ed", "aspecto": "hombre de lentes y camisa a cuadros", "papel": "protagonista"},
                       {"nombre": "Ali", "aspecto": "chica de cabello oscuro", "papel": "interés amoroso"},
                       {"nombre": "Rex", "aspecto": "hombre de traje negro", "papel": "villano"}],
        "hechos": [{"inicio": 0, "fin": 50, "personajes": ["Ed"], "importancia": 3},
                   {"inicio": 90, "fin": 100, "personajes": ["Rex"], "importancia": 5}]}


def frase(i, texto, dur=3.0, desde=0.0, **extra):
    return {"id": i, "texto": texto, "fuente": [desde, desde + dur], "dur_voz": dur, **extra}


class Tarjetas(unittest.TestCase):
    def test_presentacion_de_personaje(self):
        # 1) el rótulo entra cuando la voz dice el nombre, y solo con el nombre
        tomas = [{"n": 1, "inicio": 10, "fin": 16}]
        vistas = [{"n": 1, "descripcion": "Un hombre de lentes con camisa a cuadros entra al aula."}]
        frases = [frase(1, "Todo empieza en una escuela.", desde=7),
                  frase(2, "Aquí conocemos a Ed, un profesor sin suerte y sin muchos amigos.", dur=6.0, desde=10),
                  frase(3, "Ed no tenía amigos.", desde=16)]
        r = T.proponer(frases, MAPA, tomas, vistas)
        rot = next(t for t in r["tarjetas"] if t["tipo"] == "rotulo")
        self.assertEqual((rot["texto"], rot["frase_id"], rot["marca"]), ("Ed", 2, "[rotulo: Ed]"))
        self.assertGreater(rot["entra_s"], 0.8)                      # cuando dice «Ed», no al inicio de la frase
        self.assertEqual(rot["confianza"], "alta")                   # la toma muestra a alguien con su aspecto
        self.assertNotIn("protagonista", rot["texto"].lower())
        self.assertEqual(rot["posicion"], "abajo_izquierda")
        titulo = next(t for t in r["tarjetas"] if t["tipo"] == "titulo")
        self.assertEqual((titulo["texto"], titulo["frase_id"]), ("SEX ED", 1))

    def test_salto_de_tiempo(self):
        # 2) «un año después» lleva tarjeta grande; dos «al día siguiente» seguidos no llevan dos
        frases = [frase(1, "Ed y Ed se pelean.", desde=0), frase(2, "Ed sigue enseñando.", desde=3),
                  frase(3, "Pasaron los meses y un año después Ed seguía en la escuela.", dur=4, desde=6),
                  frase(4, "Al día siguiente volvió.", desde=10), frase(5, "Al día siguiente otra vez.", desde=40)]
        r = T.proponer(frases, MAPA, titulo="")
        tiempos = [t for t in r["tarjetas"] if t["tipo"] == "tarjeta_tiempo"]
        self.assertEqual(tiempos[0]["texto"], "UN AÑO DESPUÉS")
        self.assertEqual(tiempos[0]["confianza"], "alta")
        self.assertEqual(tiempos[0]["marca"], "[tarjeta: UN AÑO DESPUÉS]")
        self.assertGreater(tiempos[0]["entra_s"], 1.0)
        self.assertLessEqual(len(tiempos), 2)

    def test_accion_protegida_no_se_tapa(self):
        # 3) la tarjeta caería encima de la acción marcada: se corre después de ella
        momentos = {"frases": [{"id": 2, "ancla": {"inicio": 50.0, "fin": 51.2, "voz": 0.4}}]}
        frases = [frase(1, "Empieza.", desde=0),
                  frase(2, "Al día siguiente Ed abre la puerta de la escuela de golpe.", dur=4.0, desde=48)]
        r = T.proponer(frases, MAPA, momentos=momentos, titulo="")
        t = next(t for t in r["tarjetas"] if t["tipo"] == "tarjeta_tiempo")
        self.assertGreaterEqual(t["entra_s"], 1.6 - 1e-6)            # después de 0,4 + 1,2 s de acción
        self.assertIn("acción protegida", t["aviso"])
        self.assertEqual(t["estado"], "por_confirmar")

    def test_si_no_hay_hueco_queda_para_revisar(self):
        momentos = {"frases": [{"id": 2, "ancla": {"inicio": 10.0, "fin": 11.9, "voz": 0.0}}]}
        frases = [frase(1, "Empieza.", desde=0), frase(2, "Un año después, todo cambió.", dur=2.0, desde=10)]
        t = next(t for t in T.proponer(frases, MAPA, momentos=momentos, titulo="")["tarjetas"]
                 if t["tipo"] == "tarjeta_tiempo")
        self.assertEqual(t["estado"], "revisar")

    def test_no_tapa_el_plano_del_mapache(self):
        frases = [frase(1, "Empieza.", desde=0), frase(2, "Obvio, un año después nadie se acordaba.", dur=3.0,
                                                      desde=3, gesto="remate")]
        t = next(t for t in T.proponer(frases, MAPA, titulo="")["tarjetas"] if t["tipo"] == "tarjeta_tiempo")
        self.assertLessEqual(t["entra_s"] + t["dura_s"], 3.0 - 1.35 + 1e-6)  # antes de que entre el mapache

    def test_el_villano_del_final_no_se_presenta(self):
        frases = [frase(1, "Empieza.", desde=0), frase(2, "Ed habla con Rex.", desde=91),
                  frase(3, "Rex lo traiciona.", desde=94)]
        r = T.proponer(frases, MAPA, titulo="", dur_pelicula=100.0)
        self.assertFalse([t for t in r["tarjetas"] if t["texto"] == "Rex"])
        self.assertTrue(any("revelación" in d["motivo"] for d in r["descartes"] if d.get("texto") == "Rex"))

    def test_el_gancho_no_lleva_tarjetas(self):
        frases = [frase(1, "Un año después, Ed lo pierde todo.", gancho=True), frase(2, "Ed vuelve.", desde=3),
                  frase(3, "Ed enseña.", desde=6)]
        r = T.proponer(frases, MAPA, titulo="Sex Ed")
        self.assertFalse([t for t in r["tarjetas"] if t["frase_id"] == 1])
        self.assertEqual(next(t for t in r["tarjetas"] if t["tipo"] == "titulo")["frase_id"], 2)

    def test_tarjetas_separadas(self):
        frases = [frase(1, "Ed y Ali se conocen.", dur=2.0), frase(2, "Ed y Ali hablan.", dur=2.0, desde=2),
                  frase(3, "Siguen hablando.", dur=6.0, desde=4)]
        r = T.proponer(frases, MAPA, titulo="")
        inicio = {1: 0.0, 2: 2.0, 3: 4.0}
        ts = sorted(r["tarjetas"], key=lambda t: inicio[t["frase_id"]] + t["entra_s"])
        for a, b in zip(ts, ts[1:]):
            hueco = inicio[b["frase_id"]] + b["entra_s"] - (inicio[a["frase_id"]] + a["entra_s"] + a["dura_s"])
            self.assertGreaterEqual(hueco, T.SEPARACION_S - 1e-6)

    def test_rotulo_sin_hueco_se_presenta_despues(self):
        # el título ocupa el arranque: el rótulo de Ed espera a la próxima vez que se le nombra
        frases = [frase(1, "Ed llega.", dur=1.5), frase(2, "Ed enseña.", dur=1.5, desde=1.5),
                  frase(3, "Aquí está Ed otra vez, en su clase de siempre.", dur=6.0, desde=3)]
        r = T.proponer(frases, MAPA, titulo="Sex Ed")
        rot = [t for t in r["tarjetas"] if t["tipo"] == "rotulo"]
        self.assertEqual(rot[0]["frase_id"], 3)

    def test_respeta_lo_que_el_guion_ya_trae(self):
        frases = [frase(1, "Empieza.", desde=0), frase(2, "Ed, nuestro protagonista.", desde=3, rotulo="Ed"),
                  frase(3, "Ed sigue.", desde=6)]
        r = T.proponer(frases, MAPA, titulo="")
        self.assertFalse([t for t in r["tarjetas"] if t["tipo"] == "rotulo" and t["texto"] == "Ed"])

    def test_lugar(self):
        frases = [frase(1, "Empieza.", desde=0), frase(2, "Entonces Ed viaja a Nueva York para buscar trabajo.",
                                                      dur=4.0, desde=3)]
        t = next(t for t in T.proponer(frases, MAPA, titulo="")["tarjetas"] if t["tipo"] == "tarjeta_lugar")
        self.assertEqual((t["texto"], t["confianza"], t["marca"]), ("NUEVA YORK", "alta", "[lugar: NUEVA YORK]"))

    def test_formato_del_panel_de_acabado(self):
        momentos = {"frases": [{"id": 2, "ancla": {"inicio": 10.0, "fin": 11.9, "voz": 0.0}}]}
        frases = [frase(1, "Aquí conocemos a Ed, un profesor sin suerte.", dur=6.0),
                  frase(5, "La escuela era vieja y nadie quería enseñar ahí.", dur=6.0, desde=6),
                  frase(2, "Un año después, todo cambió.", dur=2.0, desde=10), frase(3, "Ed sigue.", desde=12)]
        datos = T.proponer(frases, MAPA, momentos=momentos)
        g = T.a_graficos(datos, "abc")
        self.assertEqual((g["version"], g["huella_guion"]), (1, "abc"))
        por_tipo = {x["tipo"]: x for x in g["graficos"]}
        self.assertTrue({"titulo", "tiempo"} <= set(por_tipo))
        for x in g["graficos"]:
            self.assertIn(x["posicion"], ("arriba", "abajo"))
            self.assertIn(x["estado"], ("por_confirmar", "usar", "omitir"))
            self.assertLess(x["inicio"], x["fin"])
            self.assertIsInstance(x["frase_id"], int)
        self.assertEqual(por_tipo["titulo"]["posicion"], "arriba")
        rot = T.a_graficos(T.proponer([frase(1, "Aquí conocemos a Ed.", dur=6.0), frase(2, "Ed sigue.", desde=6)],
                                      MAPA, titulo=""), "abc")["graficos"][0]
        self.assertEqual((rot["tipo"], rot["posicion"]), ("personaje", "abajo"))
        self.assertEqual(por_tipo["tiempo"]["estado"], "omitir")   # tapaba la acción: no entra sin revisarla


if __name__ == "__main__":
    unittest.main()
