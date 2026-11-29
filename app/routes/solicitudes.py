from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..db import get_db
from ..domain.errores import ReglaNegocioError
from ..domain.estados import ESTADOS, ESTUDIANTE, FLUJO, PRIORIDADES, es_gestor
from ..security import login_required, roles_requeridos
from ..services import solicitudes as srv, usuarios as srv_usuarios

bp = Blueprint("solicitudes", __name__, url_prefix="/solicitudes")

CAMPOS_FILTRO = ("q", "estado", "prioridad", "categoria_id", "responsable_id", "sin_asignar")


def _categorias(db, solo_activas=True):
    sql = "SELECT id, nombre, descripcion FROM categorias "
    return db.execute(sql + ("WHERE activa = 1 " if solo_activas else "") + "ORDER BY nombre").fetchall()


@bp.route("/")
@login_required
def lista():
    db = get_db()
    filtros = {k: request.args.get(k, "") for k in CAMPOS_FILTRO}
    return render_template("solicitudes/lista.html", filas=srv.listar(db, g.usuario, filtros),
                           filtros=filtros, categorias=_categorias(db, False),
                           funcionarios=srv_usuarios.funcionarios_activos(db))


@bp.route("/nueva", methods=["GET", "POST"])
@roles_requeridos(ESTUDIANTE)
def nueva():
    db = get_db()
    datos = {"categoria_id": "", "asunto": "", "descripcion": "", "prioridad": "media"}
    if request.method == "POST":
        datos = {k: request.form.get(k, "") for k in datos}
        try:
            s = srv.crear(db, g.usuario, **datos)
            flash(f"Solicitud {s['codigo']} registrada correctamente.", "ok")
            return redirect(url_for("solicitudes.detalle", sid=s["id"]))
        except ReglaNegocioError as e:
            flash(str(e), "error")
    return render_template("solicitudes/nueva.html", datos=datos, categorias=_categorias(db))


@bp.route("/<int:sid>")
@login_required
def detalle(sid):
    db = get_db()
    s = srv.obtener(db, sid)
    if s is None or not srv.puede_ver(g.usuario, s):
        abort(404)      # no se revela la existencia de solicitudes ajenas
    estado = s["estado"]
    paso = FLUJO.index(estado) if estado in FLUJO else (0 if estado == "REABIERTA" else -1)
    return render_template(
        "solicitudes/detalle.html", s=s, paso=paso,
        acciones=srv.acciones_disponibles(g.usuario, s),
        puede_reasignar=srv.puede_reasignar(g.usuario, s),
        puede_observar=srv.puede_observar(g.usuario, s),
        historial=srv.historial(db, sid), observaciones=srv.observaciones(db, sid),
        funcionarios=srv_usuarios.funcionarios_activos(db) if es_gestor(g.usuario) else [])


def _ejecutar(sid, accion, mensaje_ok):
    try:
        accion()
        flash(mensaje_ok, "ok")
    except ReglaNegocioError as e:
        flash(str(e), "error")
    return redirect(url_for("solicitudes.detalle", sid=sid))


@bp.route("/<int:sid>/transicion", methods=["POST"])
@login_required
def transicion(sid):
    f, db = request.form, get_db()
    destino = f.get("destino", "")
    if destino not in ESTADOS:
        abort(400)
    return _ejecutar(sid, lambda: srv.transicionar(
        db, g.usuario, sid, destino, f.get("observacion", ""), f.get("solucion", ""),
        f.get("responsable_id")), "Estado actualizado correctamente.")


@bp.route("/<int:sid>/asignar", methods=["POST"])
@login_required
def asignar(sid):
    f, db = request.form, get_db()
    return _ejecutar(sid, lambda: srv.asignar(
        db, g.usuario, sid, f.get("responsable_id"), f.get("observacion", "")),
        "Responsable asignado correctamente.")


@bp.route("/<int:sid>/observacion", methods=["POST"])
@login_required
def observacion(sid):
    db = get_db()
    return _ejecutar(sid, lambda: srv.agregar_observacion(
        db, g.usuario, sid, request.form.get("texto", "")), "Observación registrada.")
