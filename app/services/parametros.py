from ..domain.errores import ReglaNegocioError

DEFECTO = (
    ("sla_horas_baja", "120", "Horas máximas de resolución para prioridad baja"),
    ("sla_horas_media", "72", "Horas máximas de resolución para prioridad media"),
    ("sla_horas_alta", "24", "Horas máximas de resolución para prioridad alta"),
    ("sla_horas_urgente", "8", "Horas máximas de resolución para prioridad urgente"),
    ("correo_activo", "0", "Enviar también correo electrónico (1 = sí, 0 = no). Requiere variables SMTP_*"),
)


def obtener(db, clave, defecto=None):
    fila = db.execute("SELECT valor FROM parametros WHERE clave = ?", (clave,)).fetchone()
    return fila["valor"] if fila else defecto


def todos(db):
    return db.execute("SELECT * FROM parametros ORDER BY clave").fetchall()


def guardar(db, valores):
    errores = []
    limpios = {}
    for clave, valor in valores.items():
        valor = (valor or "").strip()
        if clave == "correo_activo":
            if valor not in ("0", "1"):
                errores.append("El envío de correo debe ser 0 o 1.")
        elif not valor.isdigit() or not 1 <= int(valor) <= 8760:
            errores.append(f"{clave}: ingrese un número entero de horas entre 1 y 8760.")
        limpios[clave] = valor
    if errores:
        raise ReglaNegocioError(" ".join(errores))
    for clave, valor in limpios.items():
        db.execute("UPDATE parametros SET valor = ? WHERE clave = ?", (valor, clave))
    db.commit()
