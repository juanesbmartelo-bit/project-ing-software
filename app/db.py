import sqlite3
from datetime import datetime
from pathlib import Path

from flask import current_app, g

_reloj = None  # permite fijar la hora (datos de demostración y pruebas)


def fijar_reloj(dt):
    global _reloj
    _reloj = dt


def ahora():
    return (_reloj or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def cerrar_db(_=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_app(app):
    app.teardown_appcontext(cerrar_db)


def inicializar_si_vacia(app):
    """Crea el esquema y los datos base la primera vez que se ejecuta."""
    from .seed import sembrar_base, sembrar_demo
    db = get_db()
    existe = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='usuarios'").fetchone()
    if existe:
        return
    db.executescript((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))
    sembrar_base(db)
    if app.config.get("SEED_DEMO", True):
        sembrar_demo(db)
