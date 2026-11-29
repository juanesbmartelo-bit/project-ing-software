import time

from flask import (Blueprint, flash, g, redirect, render_template, request, session, url_for)
from werkzeug.security import check_password_hash

from ..db import get_db

bp = Blueprint("auth", __name__)
MAX_INTENTOS, BLOQUEO_SEGUNDOS = 5, 300
_fallos = {}  # correo -> (intentos, instante del último fallo)


def _bloqueado(correo):
    n, t = _fallos.get(correo, (0, 0))
    if n >= MAX_INTENTOS and time.time() - t < BLOQUEO_SEGUNDOS:
        return True
    if time.time() - t >= BLOQUEO_SEGUNDOS:
        _fallos.pop(correo, None)
    return False


def _destino_seguro(destino):
    # Evita redirecciones abiertas: solo rutas internas
    return destino if destino and destino.startswith("/") and not destino.startswith("//") else None


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.usuario:
        return redirect(url_for("main.inicio"))
    if request.method == "POST":
        correo = request.form.get("correo", "").strip().lower()
        clave = request.form.get("clave", "")
        if _bloqueado(correo):
            flash("Demasiados intentos fallidos. Espere unos minutos para volver a intentar.", "error")
            return render_template("login.html", correo=correo), 429
        fila = get_db().execute("SELECT * FROM usuarios WHERE correo = ? AND activo = 1",
                                (correo,)).fetchone()
        if fila and check_password_hash(fila["password_hash"], clave):
            _fallos.pop(correo, None)
            session.clear()
            session["uid"] = fila["id"]
            return redirect(_destino_seguro(request.args.get("next")) or url_for("main.inicio"))
        n, _ = _fallos.get(correo, (0, 0))
        _fallos[correo] = (n + 1, time.time())
        flash("Correo o contraseña incorrectos.", "error")
        return render_template("login.html", correo=correo), 401
    return render_template("login.html", correo="")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
