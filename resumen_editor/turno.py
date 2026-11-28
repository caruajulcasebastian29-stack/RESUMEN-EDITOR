"""Turno de la tarjeta de video.

La tarjeta de 4 GB solo aguanta un trabajo de IA a la vez. Proyectos, videos de referencia, el personaje
y el estudio del cerebro piden turno aquí; mientras esperan, se pueden pausar.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager

TURNO = threading.Lock()


@contextmanager
def turno(revisar=None, esperando=None):
    """Espera el turno. `revisar` se llama cada 2 s (puede lanzar una excepción para dejar de esperar);
    `esperando` se llama una vez si hay que esperar, para avisar en la ventana."""
    avisado = False
    while not TURNO.acquire(timeout=2):
        if revisar:
            revisar()
        if esperando and not avisado:
            esperando()
            avisado = True
    try:
        yield
    finally:
        TURNO.release()


def ocupado() -> bool:
    return TURNO.locked()
