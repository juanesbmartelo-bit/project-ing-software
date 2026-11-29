"""Bus de eventos mínimo (patrón Observer).

Los servicios emiten eventos de dominio y los observadores (notificaciones,
correo) reaccionan sin que el servicio de solicitudes los conozca.
"""
import logging

_log = logging.getLogger(__name__)
_observadores = {}


def suscribir(evento, funcion):
    lista = _observadores.setdefault(evento, [])
    if funcion not in lista:          # idempotente
        lista.append(funcion)


def emitir(evento, **datos):
    for funcion in list(_observadores.get(evento, [])):
        try:
            funcion(**datos)
        except Exception:             # un observador nunca rompe la operación principal
            _log.exception("Falló el observador %s del evento %s", funcion.__name__, evento)
