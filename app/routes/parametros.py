from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..db import get_db
from ..domain.errores import ReglaNegocioError
from ..domain.estados import ADMIN
from ..security import roles_requeridos
from ..services import parametros as srv

bp = Blueprint("parametros", __name__, url_prefix="/parametros")


@bp.route("/", methods=["GET", "POST"])
@roles_requeridos(ADMIN)
def editar():
    db = get_db()
    if request.method == "POST":
        valores = {p["clave"]: request.form.get(p["clave"], "") for p in srv.todos(db)}
        try:
            srv.guardar(db, valores)
            flash("Parámetros guardados.", "ok")
            return redirect(url_for("parametros.editar"))
        except ReglaNegocioError as e:
            flash(str(e), "error")
    return render_template("parametros.html", parametros=srv.todos(db))
