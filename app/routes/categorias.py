import sqlite3

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..db import get_db
from ..domain.errores import ReglaNegocioError
from ..domain.estados import ADMIN
from ..security import roles_requeridos

bp = Blueprint("categorias", __name__, url_prefix="/categorias")


def _guardar(db, cid, f):
    nombre = (f.get("nombre") or "").strip()
    descripcion = (f.get("descripcion") or "").strip()
    if not 3 <= len(nombre) <= 80:
        raise ReglaNegocioError("El nombre de la categoría debe tener entre 3 y 80 caracteres.")
    try:
        if cid is None:
            db.execute("INSERT INTO categorias(nombre, descripcion) VALUES (?,?)", (nombre, descripcion))
        else:
            db.execute("UPDATE categorias SET nombre=?, descripcion=?, activa=? WHERE id=?",
                       (nombre, descripcion, 1 if f.get("activa") == "1" else 0, cid))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise ReglaNegocioError("Ya existe una categoría con ese nombre.")


@bp.route("/")
@roles_requeridos(ADMIN)
def lista():
    filas = get_db().execute(
        "SELECT c.*, (SELECT COUNT(*) FROM solicitudes s WHERE s.categoria_id = c.id) AS usos "
        "FROM categorias c ORDER BY c.activa DESC, c.nombre").fetchall()
    return render_template("categorias/lista.html", categorias=filas)


@bp.route("/nueva", methods=["GET", "POST"])
@roles_requeridos(ADMIN)
def nueva():
    c = {"nombre": "", "descripcion": "", "activa": 1}
    if request.method == "POST":
        c = {"nombre": request.form.get("nombre", ""), "descripcion": request.form.get("descripcion", ""),
             "activa": 1}
        try:
            _guardar(get_db(), None, request.form)
            flash("Categoría creada.", "ok")
            return redirect(url_for("categorias.lista"))
        except ReglaNegocioError as e:
            flash(str(e), "error")
    return render_template("categorias/form.html", c=c, editando=False)


@bp.route("/<int:cid>/editar", methods=["GET", "POST"])
@roles_requeridos(ADMIN)
def editar(cid):
    db = get_db()
    c = db.execute("SELECT * FROM categorias WHERE id = ?", (cid,)).fetchone()
    if c is None:
        abort(404)
    if request.method == "POST":
        try:
            _guardar(db, cid, request.form)
            flash("Categoría actualizada.", "ok")
            return redirect(url_for("categorias.lista"))
        except ReglaNegocioError as e:
            flash(str(e), "error")
            c = {"id": cid, "nombre": request.form.get("nombre", ""),
                 "descripcion": request.form.get("descripcion", ""),
                 "activa": 1 if request.form.get("activa") == "1" else 0}
    return render_template("categorias/form.html", c=c, editando=True)
