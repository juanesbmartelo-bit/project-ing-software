from flask import Blueprint, g, render_template

from ..db import get_db
from ..security import login_required
from ..services import solicitudes as srv

bp = Blueprint("main", __name__)


@bp.route("/")
@login_required
def inicio():
    db = get_db()
    conteo = srv.conteo_por_estado(db, g.usuario)
    recientes = srv.listar(db, g.usuario, {}, limite=6)
    sin_asignar = conteo["REGISTRADA"]
    return render_template("inicio.html", conteo=conteo, recientes=recientes,
                           sin_asignar=sin_asignar)
