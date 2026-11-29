from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..db import get_db
from ..domain.errores import ReglaNegocioError
from ..domain.estados import ADMIN, ROLES
from ..security import roles_requeridos
from ..services import usuarios as srv

bp = Blueprint("usuarios", __name__, url_prefix="/usuarios")


@bp.route("/")
@roles_requeridos(ADMIN)
def lista():
    return render_template("usuarios/lista.html", usuarios=srv.listar(get_db()))


@bp.route("/nuevo", methods=["GET", "POST"])
@roles_requeridos(ADMIN)
def nuevo():
    datos = {"nombre": "", "correo": "", "rol": "estudiante"}
    if request.method == "POST":
        datos = {k: request.form.get(k, "") for k in datos}
        try:
            srv.crear(get_db(), datos["nombre"], datos["correo"], request.form.get("clave", ""),
                      datos["rol"])
            flash("Usuario creado correctamente.", "ok")
            return redirect(url_for("usuarios.lista"))
        except ReglaNegocioError as e:
            flash(str(e), "error")
    return render_template("usuarios/form.html", u=datos, roles=ROLES, editando=False)


@bp.route("/<int:uid>/editar", methods=["GET", "POST"])
@roles_requeridos(ADMIN)
def editar(uid):
    db = get_db()
    u = srv.obtener(db, uid)
    if u is None:
        abort(404)
    if request.method == "POST":
        f = request.form
        try:
            srv.actualizar(db, g.usuario, uid, f.get("nombre"), f.get("correo"), f.get("rol"),
                           f.get("activo") == "1", f.get("clave", ""))
            flash("Usuario actualizado.", "ok")
            return redirect(url_for("usuarios.lista"))
        except ReglaNegocioError as e:
            flash(str(e), "error")
            u = {"id": uid, "nombre": f.get("nombre", ""), "correo": f.get("correo", ""),
                 "rol": f.get("rol", ""), "activo": 1 if f.get("activo") == "1" else 0}
    return render_template("usuarios/form.html", u=u, roles=ROLES, editando=True)
