from flask import Blueprint, abort, g, redirect, render_template, url_for

from ..db import get_db
from ..security import login_required
from ..services import notificaciones as srv

bp = Blueprint("notificaciones", __name__, url_prefix="/notificaciones")


@bp.route("/")
@login_required
def lista():
    return render_template("notificaciones.html", filas=srv.listar(get_db(), g.usuario["id"]))


@bp.route("/<int:nid>/abrir")
@login_required
def abrir(nid):
    db = get_db()
    n = db.execute("SELECT * FROM notificaciones WHERE id = ? AND usuario_id = ?",
                   (nid, g.usuario["id"])).fetchone()
    if n is None:
        abort(404)
    srv.marcar_leida(db, g.usuario["id"], nid)
    if n["solicitud_id"]:
        return redirect(url_for("solicitudes.detalle", sid=n["solicitud_id"]))
    return redirect(url_for("notificaciones.lista"))


@bp.route("/leer-todas", methods=["POST"])
@login_required
def leer_todas():
    srv.marcar_todas(get_db(), g.usuario["id"])
    return redirect(url_for("notificaciones.lista"))
