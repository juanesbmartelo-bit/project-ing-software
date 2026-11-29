"""Casos de uso sobre solicitudes. Aquí se aplican las reglas de negocio."""
import re
import uuid

from .. import eventos
from ..db import ahora
from ..domain.errores import PermisoError, ReglaNegocioError
from ..domain.estados import (ADMIN, ESTADOS, ESTUDIANTE, ETIQUETAS, FUNCIONARIO,
                              PRIORIDADES, REQUIERE, SUPERVISOR, es_gestor, es_responsable,
                              obtener_estado)

BASE = (
    "SELECT s.*, c.nombre AS categoria, sol.nombre AS solicitante, "
    "sol.correo AS solicitante_correo, resp.nombre AS responsable "
    "FROM solicitudes s "
    "JOIN categorias c ON c.id = s.categoria_id "
    "JOIN usuarios sol ON sol.id = s.solicitante_id "
    "LEFT JOIN usuarios resp ON resp.id = s.responsable_id ")


def _int(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- consultas
def obtener(db, sid):
    return db.execute(BASE + "WHERE s.id = ?", (sid,)).fetchone()


def puede_ver(u, s):
    """El estudiante solo ve las suyas; el funcionario las asignadas a él."""
    if u["rol"] in (ADMIN, SUPERVISOR):
        return True
    if u["rol"] == ESTUDIANTE:
        return s["solicitante_id"] == u["id"]
    if u["rol"] == FUNCIONARIO:
        return s["responsable_id"] == u["id"]
    return False


def _visibilidad(u):
    if u["rol"] in (ADMIN, SUPERVISOR):
        return "1=1", []
    if u["rol"] == ESTUDIANTE:
        return "s.solicitante_id = ?", [u["id"]]
    if u["rol"] == FUNCIONARIO:
        return "s.responsable_id = ?", [u["id"]]
    return "0=1", []


def construir_filtros(f):
    """Convierte filtros de formulario en cláusulas SQL parametrizadas."""
    c, p = [], []
    if f.get("estado") in ESTADOS:
        c.append("s.estado = ?"); p.append(f["estado"])
    if f.get("prioridad") in PRIORIDADES:
        c.append("s.prioridad = ?"); p.append(f["prioridad"])
    if _int(f.get("categoria_id")):
        c.append("s.categoria_id = ?"); p.append(_int(f["categoria_id"]))
    if _int(f.get("responsable_id")):
        c.append("s.responsable_id = ?"); p.append(_int(f["responsable_id"]))
    if f.get("sin_asignar"):
        c.append("s.responsable_id IS NULL")
    for clave, op in (("desde", ">="), ("hasta", "<=")):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", f.get(clave) or ""):
            c.append(f"date(s.fecha_registro) {op} ?"); p.append(f[clave])
    q = (f.get("q") or "").strip()
    if q:
        c.append("(s.codigo LIKE ? OR s.asunto LIKE ?)"); p += [f"%{q}%", f"%{q}%"]
    return c, p


def listar(db, usuario, filtros=None, limite=300):
    vis, pv = _visibilidad(usuario)
    c, p = construir_filtros(filtros or {})
    where = " AND ".join([vis] + c)
    sql = BASE + f"WHERE {where} ORDER BY s.actualizado_en DESC, s.id DESC"
    if limite:
        sql += f" LIMIT {int(limite)}"
    return db.execute(sql, pv + p).fetchall()


def conteo_por_estado(db, usuario):
    vis, pv = _visibilidad(usuario)
    filas = db.execute(f"SELECT s.estado, COUNT(*) AS n FROM solicitudes s WHERE {vis} "
                       "GROUP BY s.estado", pv).fetchall()
    return {e: 0 for e in ESTADOS} | {f["estado"]: f["n"] for f in filas}


def historial(db, sid):
    return db.execute(
        "SELECT h.*, u.nombre AS usuario FROM historial h JOIN usuarios u ON u.id = h.usuario_id "
        "WHERE h.solicitud_id = ? ORDER BY h.id", (sid,)).fetchall()


def observaciones(db, sid):
    return db.execute(
        "SELECT o.*, u.nombre AS usuario FROM observaciones o JOIN usuarios u ON u.id = o.usuario_id "
        "WHERE o.solicitud_id = ? ORDER BY o.id", (sid,)).fetchall()


def acciones_disponibles(usuario, s):
    estado = obtener_estado(s["estado"])
    return [{"destino": d, "etiqueta": ETIQUETAS[d], "requiere": REQUIERE.get(d),
             "peligro": d == "RECHAZADA"}
            for d in estado.destinos if estado.autoriza(usuario, s, d)]


def puede_reasignar(usuario, s):
    return es_gestor(usuario) and s["estado"] in ("ASIGNADA", "EN_PROCESO")


def puede_observar(usuario, s):
    return (s["estado"] not in ("CERRADA", "RECHAZADA")
            and (es_gestor(usuario) or es_responsable(usuario, s)))


# ---------------------------------------------------------------- comandos
def _registrar_historial(db, sid, usuario_id, accion, anterior, nuevo, observacion):
    db.execute("INSERT INTO historial(solicitud_id, fecha, usuario_id, accion, estado_anterior, "
               "estado_nuevo, observacion) VALUES (?,?,?,?,?,?,?)",
               (sid, ahora(), usuario_id, accion, anterior, nuevo, observacion))


def crear(db, usuario, categoria_id, asunto, descripcion, prioridad):
    if usuario["rol"] != ESTUDIANTE:
        raise PermisoError("Solo un estudiante puede registrar solicitudes.")
    asunto, descripcion = (asunto or "").strip(), (descripcion or "").strip()
    prioridad = (prioridad or "").strip().lower()
    errores = []
    if not 5 <= len(asunto) <= 120:
        errores.append("El asunto debe tener entre 5 y 120 caracteres.")
    if not 10 <= len(descripcion) <= 4000:
        errores.append("La descripción debe tener entre 10 y 4000 caracteres.")
    if prioridad not in PRIORIDADES:
        errores.append("Seleccione una prioridad válida.")
    cat = db.execute("SELECT id FROM categorias WHERE id = ? AND activa = 1",
                     (_int(categoria_id),)).fetchone()
    if cat is None:
        errores.append("Toda solicitud debe tener una categoría válida.")
    if errores:
        raise ReglaNegocioError(" ".join(errores))
    momento = ahora()
    try:
        cur = db.execute(
            "INSERT INTO solicitudes(codigo, fecha_registro, solicitante_id, categoria_id, asunto, "
            "descripcion, prioridad, estado, actualizado_en) VALUES (?,?,?,?,?,?,?,'REGISTRADA',?)",
            (f"TMP-{uuid.uuid4().hex}", momento, usuario["id"], cat["id"], asunto, descripcion,
             prioridad, momento))
        sid = cur.lastrowid
        db.execute("UPDATE solicitudes SET codigo = ? WHERE id = ?",
                   (f"SOL-{momento[:4]}-{sid:04d}", sid))
        _registrar_historial(db, sid, usuario["id"], "REGISTRO", None, "REGISTRADA",
                             "Solicitud registrada")
        db.commit()
    except Exception:
        db.rollback()
        raise
    s = obtener(db, sid)
    eventos.emitir("solicitud_registrada", db=db, solicitud=s, actor=usuario)
    return s


def _funcionario_valido(db, responsable_id):
    f = db.execute(
        "SELECT u.id, u.nombre FROM usuarios u JOIN roles r ON r.id = u.rol_id "
        "WHERE u.id = ? AND u.activo = 1 AND r.nombre = 'funcionario'",
        (_int(responsable_id),)).fetchone()
    if f is None:
        raise ReglaNegocioError("Seleccione un funcionario activo como responsable.")
    return f


def _cargar(db, usuario, sid):
    s = obtener(db, sid)
    if s is None or not puede_ver(usuario, s):
        raise ReglaNegocioError("La solicitud no existe o no tiene acceso a ella.")
    return s


def transicionar(db, usuario, sid, destino, observacion="", solucion="", responsable_id=None):
    s = _cargar(db, usuario, sid)
    actual = s["estado"]
    estado = obtener_estado(actual)
    if not estado.puede_ir_a(destino):
        raise ReglaNegocioError(f"Transición no permitida: {actual} → {destino}.")
    if not estado.autoriza(usuario, s, destino):
        raise PermisoError("No tiene autorización para realizar este cambio de estado.")

    observacion = (observacion or "").strip()
    cambios = {"estado": destino, "actualizado_en": ahora()}

    if destino == "ASIGNADA":
        resp = _funcionario_valido(db, responsable_id)
        cambios["responsable_id"] = resp["id"]
        observacion = observacion or f"Asignada a {resp['nombre']}"
    elif destino == "EN_PROCESO":
        if s["responsable_id"] is None:
            raise ReglaNegocioError("No se puede iniciar la atención sin responsable asignado.")
        observacion = observacion or "Atención iniciada"
    elif destino == "RESUELTA":
        solucion = (solucion or "").strip()
        if len(solucion) < 10:
            raise ReglaNegocioError(
                "Para marcar la solicitud como Resuelta debe registrar la solución aplicada "
                "(mínimo 10 caracteres).")
        cambios.update(solucion=solucion, fecha_resolucion=ahora())
        observacion = observacion or f"Solución: {solucion}"
    elif destino == "CERRADA":
        cambios["fecha_cierre"] = ahora()
        observacion = observacion or "Solicitud cerrada"
    elif destino in ("RECHAZADA", "REABIERTA"):
        if len(observacion) < 5:
            raise ReglaNegocioError("Debe indicar el motivo (mínimo 5 caracteres).")
        if destino == "REABIERTA":
            cambios.update(fecha_resolucion=None, fecha_cierre=None)

    # Los nombres de columna provienen del código, nunca del usuario.
    sets = ", ".join(f"{k} = ?" for k in cambios)
    try:
        db.execute(f"UPDATE solicitudes SET {sets} WHERE id = ?", [*cambios.values(), sid])
        _registrar_historial(db, sid, usuario["id"], "CAMBIO_ESTADO", actual, destino, observacion)
        db.commit()
    except Exception:
        db.rollback()
        raise
    nueva = obtener(db, sid)
    if destino == "ASIGNADA":
        eventos.emitir("solicitud_asignada", db=db, solicitud=nueva, actor=usuario,
                       responsable_anterior_id=s["responsable_id"])
    else:
        eventos.emitir("estado_cambiado", db=db, solicitud=nueva, actor=usuario,
                       anterior=actual, nuevo=destino, observacion=observacion)
    return nueva


def asignar(db, usuario, sid, responsable_id, observacion=""):
    """Asigna (REGISTRADA/REABIERTA) o reasigna (ASIGNADA/EN_PROCESO) el responsable."""
    s = _cargar(db, usuario, sid)
    if not es_gestor(usuario):
        raise PermisoError("Solo un usuario autorizado puede asignar o reasignar responsables.")
    if s["estado"] in ("REGISTRADA", "REABIERTA"):
        return transicionar(db, usuario, sid, "ASIGNADA", observacion,
                            responsable_id=responsable_id)
    if s["estado"] not in ("ASIGNADA", "EN_PROCESO"):
        raise ReglaNegocioError(f"No se puede asignar una solicitud en estado {s['estado']}.")
    resp = _funcionario_valido(db, responsable_id)
    if resp["id"] == s["responsable_id"]:
        raise ReglaNegocioError("Ese funcionario ya es el responsable de la solicitud.")
    texto = (observacion or "").strip() or f"Reasignada a {resp['nombre']}"
    try:
        db.execute("UPDATE solicitudes SET responsable_id = ?, actualizado_en = ? WHERE id = ?",
                   (resp["id"], ahora(), sid))
        _registrar_historial(db, sid, usuario["id"], "REASIGNACION", s["estado"], s["estado"],
                             texto)
        db.commit()
    except Exception:
        db.rollback()
        raise
    nueva = obtener(db, sid)
    eventos.emitir("solicitud_asignada", db=db, solicitud=nueva, actor=usuario,
                   responsable_anterior_id=s["responsable_id"])
    return nueva


def agregar_observacion(db, usuario, sid, texto):
    s = _cargar(db, usuario, sid)
    if s["estado"] in ("CERRADA", "RECHAZADA"):
        raise ReglaNegocioError(
            "Una solicitud cerrada o rechazada no puede modificarse; debe reabrirse primero.")
    if not puede_observar(usuario, s):
        raise PermisoError("No tiene autorización para registrar observaciones.")
    texto = (texto or "").strip()
    if len(texto) < 3:
        raise ReglaNegocioError("Escriba la observación (mínimo 3 caracteres).")
    try:
        db.execute("INSERT INTO observaciones(solicitud_id, fecha, usuario_id, texto) VALUES (?,?,?,?)",
                   (sid, ahora(), usuario["id"], texto))
        db.execute("UPDATE solicitudes SET actualizado_en = ? WHERE id = ?", (ahora(), sid))
        _registrar_historial(db, sid, usuario["id"], "OBSERVACION", s["estado"], s["estado"], texto)
        db.commit()
    except Exception:
        db.rollback()
        raise
    eventos.emitir("observacion_agregada", db=db, solicitud=obtener(db, sid), actor=usuario,
                   texto=texto)
