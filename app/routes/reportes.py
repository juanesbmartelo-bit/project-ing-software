from flask import Blueprint, Response, g, render_template, request

from ..db import get_db
from ..domain.estados import ADMIN, SUPERVISOR
from ..security import roles_requeridos
from ..services import reportes as srv, solicitudes as srv_sol, usuarios as srv_usuarios

bp = Blueprint("reportes", __name__, url_prefix="/reportes")
CAMPOS = ("estado", "categoria_id", "prioridad", "responsable_id", "desde", "hasta")


def _filtros():
    return {k: request.args.get(k, "") for k in CAMPOS}


@bp.route("/")
@roles_requeridos(SUPERVISOR, ADMIN)
def indice():
    db, filtros = get_db(), _filtros()
    return render_template(
        "reportes.html", r=srv.generar(db, filtros), filtros=filtros,
        exportar_args={k: v for k, v in filtros.items() if v},
        filas=srv_sol.listar(db, g.usuario, filtros, limite=100),
        categorias=db.execute("SELECT id, nombre FROM categorias ORDER BY nombre").fetchall(),
        funcionarios=srv_usuarios.funcionarios_activos(db))


@bp.route("/exportar.csv")
@roles_requeridos(SUPERVISOR, ADMIN)
def exportar():
    filas = srv_sol.listar(get_db(), g.usuario, _filtros(), limite=None)
    return Response(srv.exportar_csv(filas), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=solicitudes.csv"})
