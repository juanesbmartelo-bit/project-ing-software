"""Notificaciones internas (observador de los eventos de solicitudes) y correo opcional."""
from .. import eventos
from ..db import ahora
from . import correo


def crear(db, usuario_id, solicitud, mensaje):
    db.execute("INSERT INTO notificaciones(usuario_id, solicitud_id, mensaje, leida, fecha) "
               "VALUES (?,?,?,0,?)", (usuario_id, solicitud["id"], mensaje, ahora()))
    db.commit()
    u = db.execute("SELECT correo FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
    if u:
        correo.enviar_si_activo(db, u["correo"], f"[{solicitud['codigo']}] Actualización", mensaje)


def _gestores(db):
    return [f["id"] for f in db.execute(
        "SELECT u.id FROM usuarios u JOIN roles r ON r.id = u.rol_id "
        "WHERE r.nombre IN ('administrador','supervisor') AND u.activo = 1")]


def _notificar(db, destinos, actor, solicitud, mensaje):
    for uid in dict.fromkeys(d for d in destinos if d and d != actor["id"]):
        crear(db, uid, solicitud, mensaje)


# ---- observadores -----------------------------------------------------------
def al_registrar(db, solicitud, actor):
    _notificar(db, _gestores(db), actor, solicitud,
               f"Nueva solicitud {solicitud['codigo']} ({solicitud['categoria']}, prioridad "
               f"{solicitud['prioridad']}) registrada por {solicitud['solicitante']}.")


def al_asignar(db, solicitud, actor, responsable_anterior_id=None):
    _notificar(db, [solicitud["responsable_id"]], actor, solicitud,
               f"Se le asignó la solicitud {solicitud['codigo']}: {solicitud['asunto']}.")
    _notificar(db, [solicitud["solicitante_id"]], actor, solicitud,
               f"Su solicitud {solicitud['codigo']} fue asignada a {solicitud['responsable']}.")
    if responsable_anterior_id and responsable_anterior_id != solicitud["responsable_id"]:
        _notificar(db, [responsable_anterior_id], actor, solicitud,
                   f"La solicitud {solicitud['codigo']} fue reasignada a {solicitud['responsable']}.")


def al_cambiar_estado(db, solicitud, actor, anterior, nuevo, observacion):
    texto = (f"La solicitud {solicitud['codigo']} pasó de {anterior} a {nuevo}.")
    _notificar(db, [solicitud["solicitante_id"], solicitud["responsable_id"]],
               actor, solicitud, texto)
    if nuevo in ("RECHAZADA", "REABIERTA"):
        _notificar(db, _gestores(db), actor, solicitud, texto)


def al_observar(db, solicitud, actor, texto):
    _notificar(db, [solicitud["solicitante_id"]], actor, solicitud,
               f"Nueva observación en su solicitud {solicitud['codigo']}.")


def registrar_observadores():
    eventos.suscribir("solicitud_registrada", al_registrar)
    eventos.suscribir("solicitud_asignada", al_asignar)
    eventos.suscribir("estado_cambiado", al_cambiar_estado)
    eventos.suscribir("observacion_agregada", al_observar)


# ---- consultas --------------------------------------------------------------
def no_leidas(db, usuario_id):
    return db.execute("SELECT COUNT(*) AS n FROM notificaciones WHERE usuario_id=? AND leida=0",
                      (usuario_id,)).fetchone()["n"]


def listar(db, usuario_id, limite=100):
    return db.execute(
        "SELECT n.*, s.codigo FROM notificaciones n LEFT JOIN solicitudes s ON s.id = n.solicitud_id "
        "WHERE n.usuario_id = ? ORDER BY n.id DESC LIMIT ?", (usuario_id, limite)).fetchall()


def marcar_leida(db, usuario_id, nid):
    db.execute("UPDATE notificaciones SET leida=1 WHERE id=? AND usuario_id=?", (nid, usuario_id))
    db.commit()


def marcar_todas(db, usuario_id):
    db.execute("UPDATE notificaciones SET leida=1 WHERE usuario_id=?", (usuario_id,))
    db.commit()
