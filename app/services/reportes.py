"""Reportes y estadísticas para el supervisor."""
import csv
import io
from datetime import datetime

from ..domain.estados import ESTADOS, PRIORIDADES
from . import parametros
from .solicitudes import construir_filtros

_FMT = "%Y-%m-%d %H:%M:%S"


def _donde(filtros):
    c, p = construir_filtros(filtros)
    return "WHERE " + " AND ".join(["1=1"] + c), p


def _con_porcentaje(filas, total):
    return [{"clave": f["clave"], "n": f["n"],
             "pct": round(f["n"] * 100 / total) if total else 0} for f in filas]


def generar(db, filtros):
    donde, p = _donde(filtros)
    total = db.execute(f"SELECT COUNT(*) AS n FROM solicitudes s {donde}", p).fetchone()["n"]

    def agrupar(sql, orden=None):
        filas = [dict(f) for f in db.execute(sql, p).fetchall()]
        if orden:
            filas.sort(key=lambda f: orden.index(f["clave"]) if f["clave"] in orden else 99)
        return _con_porcentaje(filas, total)

    por_estado = agrupar(f"SELECT s.estado AS clave, COUNT(*) AS n FROM solicitudes s {donde} "
                         "GROUP BY s.estado", ESTADOS)
    por_prioridad = agrupar(f"SELECT s.prioridad AS clave, COUNT(*) AS n FROM solicitudes s {donde} "
                            "GROUP BY s.prioridad", PRIORIDADES)
    por_categoria = agrupar(f"SELECT c.nombre AS clave, COUNT(*) AS n FROM solicitudes s "
                            f"JOIN categorias c ON c.id = s.categoria_id {donde} "
                            "GROUP BY c.nombre ORDER BY n DESC")
    por_responsable = agrupar(f"SELECT COALESCE(u.nombre, 'Sin asignar') AS clave, COUNT(*) AS n "
                              f"FROM solicitudes s LEFT JOIN usuarios u ON u.id = s.responsable_id "
                              f"{donde} GROUP BY clave ORDER BY n DESC")
    por_periodo = agrupar(f"SELECT substr(s.fecha_registro, 1, 7) AS clave, COUNT(*) AS n "
                          f"FROM solicitudes s {donde} GROUP BY clave ORDER BY clave")

    # Tiempos de resolución y cumplimiento del tiempo de respuesta (parámetros SLA)
    resueltas = db.execute(
        f"SELECT s.prioridad, s.fecha_registro, s.fecha_resolucion FROM solicitudes s {donde} "
        "AND s.fecha_resolucion IS NOT NULL", p).fetchall()
    horas, cumplen = [], 0
    for r in resueltas:
        h = (datetime.strptime(r["fecha_resolucion"], _FMT)
             - datetime.strptime(r["fecha_registro"], _FMT)).total_seconds() / 3600
        horas.append(h)
        limite = int(parametros.obtener(db, f"sla_horas_{r['prioridad']}", "72"))
        cumplen += h <= limite
    conteo = {f["clave"]: f["n"] for f in por_estado}
    abiertas = sum(conteo.get(e, 0) for e in ("REGISTRADA", "ASIGNADA", "EN_PROCESO", "REABIERTA"))
    return {
        "total": total,
        "abiertas": abiertas,
        "finalizadas": conteo.get("RESUELTA", 0) + conteo.get("CERRADA", 0),
        "horas_promedio": round(sum(horas) / len(horas), 1) if horas else None,
        "cumplimiento": round(cumplen * 100 / len(horas)) if horas else None,
        "n_medidas": len(horas),
        "por_estado": por_estado, "por_prioridad": por_prioridad,
        "por_categoria": por_categoria, "por_responsable": por_responsable,
        "por_periodo": por_periodo,
    }


def _seguro(valor):
    """Evita inyección de fórmulas al abrir el CSV en una hoja de cálculo."""
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto[:1] in ("=", "+", "-", "@") else texto


def exportar_csv(filas):
    salida = io.StringIO()
    w = csv.writer(salida)
    w.writerow(["Código", "Fecha de registro", "Solicitante", "Categoría", "Asunto", "Prioridad",
                "Responsable", "Estado", "Solución"])
    for s in filas:
        w.writerow([_seguro(s[k]) for k in (
            "codigo", "fecha_registro", "solicitante", "categoria", "asunto", "prioridad",
            "responsable", "estado", "solucion")])
    return "\ufeff" + salida.getvalue()
