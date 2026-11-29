import os
import secrets
from datetime import datetime

from flask import Flask, g, render_template

from . import db as basedatos
from .domain.estados import ESTADOS, FLUJO, PRIORIDADES
from .security import cargar_usuario, generar_csrf, validar_csrf
from .services import notificaciones as srv_notif

ETIQUETA_ESTADO = {
    "REGISTRADA": "Registrada", "ASIGNADA": "Asignada", "EN_PROCESO": "En proceso",
    "RESUELTA": "Resuelta", "CERRADA": "Cerrada", "RECHAZADA": "Rechazada",
    "REABIERTA": "Reabierta"}


def _clave_secreta(ruta_instancia):
    """Usa SGSU_SECRET_KEY o genera una clave persistente en instance/."""
    if os.environ.get("SGSU_SECRET_KEY"):
        return os.environ["SGSU_SECRET_KEY"]
    archivo = os.path.join(ruta_instancia, "secret.key")
    if not os.path.exists(archivo):
        with open(archivo, "w") as f:
            f.write(secrets.token_hex(32))
    with open(archivo) as f:
        return f.read().strip()


def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.from_mapping(
        DATABASE=os.path.join(app.instance_path, "sgsu.db"),
        SECRET_KEY=_clave_secreta(app.instance_path),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SEED_DEMO=os.environ.get("SGSU_SEED_DEMO", "1") == "1",
        CSRF_ACTIVO=True,
    )
    if config:
        app.config.update(config)

    basedatos.init_app(app)
    srv_notif.registrar_observadores()
    with app.app_context():
        basedatos.inicializar_si_vacia(app)
        basedatos.cerrar_db()

    app.before_request(cargar_usuario)
    app.before_request(validar_csrf)

    from .routes import (auth, categorias, main, notificaciones, parametros, reportes,
                         solicitudes, usuarios)
    for modulo in (main, auth, solicitudes, usuarios, categorias, parametros, notificaciones,
                   reportes):
        app.register_blueprint(modulo.bp)

    @app.template_filter("estado_txt")
    def estado_txt(valor):
        return ETIQUETA_ESTADO.get(valor, valor)

    @app.template_filter("fecha")
    def fecha(valor):
        try:
            return datetime.strptime(valor, "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
        except (TypeError, ValueError):
            return "—"

    app.jinja_env.globals["csrf_token"] = generar_csrf   # visible también dentro de macros

    @app.context_processor
    def contexto():
        no_leidas = 0
        if g.get("usuario"):
            no_leidas = srv_notif.no_leidas(basedatos.get_db(), g.usuario["id"])
        return {"no_leidas": no_leidas, "ESTADOS": ESTADOS,
                "FLUJO": FLUJO, "PRIORIDADES": PRIORIDADES, "ETIQUETA_ESTADO": ETIQUETA_ESTADO}

    for codigo, titulo, texto in (
            (400, "Solicitud no válida", "No se pudo procesar la petición."),
            (403, "Acceso restringido", "Su rol no tiene permiso para ver esta sección."),
            (404, "No encontrado", "La página o la solicitud que busca no existe o no tiene acceso a ella.")):
        app.register_error_handler(
            codigo, lambda e, c=codigo, t=titulo, x=texto: (
                render_template("error.html", codigo=c, titulo=t,
                                texto=getattr(e, "description", x) if c == 400 else x), c))
    return app
