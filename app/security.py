import hmac
import secrets
from functools import wraps

from flask import abort, current_app, g, redirect, request, session, url_for

from .db import get_db


def cargar_usuario():
    """Carga el usuario autenticado (solo si sigue activo)."""
    g.usuario = None
    uid = session.get("uid")
    if uid:
        fila = get_db().execute(
            "SELECT u.*, r.nombre AS rol FROM usuarios u JOIN roles r ON r.id = u.rol_id "
            "WHERE u.id = ? AND u.activo = 1", (uid,)).fetchone()
        if fila:
            g.usuario = fila
        else:
            session.clear()


def generar_csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def validar_csrf():
    if not current_app.config.get("CSRF_ACTIVO", True):
        return
    if request.method == "POST":
        token = request.form.get("csrf_token", "")
        if not token or not hmac.compare_digest(token, session.get("csrf", "")):
            abort(400, "La sesión del formulario expiró. Recargue la página e intente de nuevo.")


def login_required(f):
    @wraps(f)
    def envoltura(*a, **kw):
        if g.usuario is None:
            return redirect(url_for("auth.login", next=request.path))
        return f(*a, **kw)
    return envoltura


def roles_requeridos(*roles):
    def decorador(f):
        @wraps(f)
        @login_required
        def envoltura(*a, **kw):
            if g.usuario["rol"] not in roles:
                abort(403)
            return f(*a, **kw)
        return envoltura
    return decorador
