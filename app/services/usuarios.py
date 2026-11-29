import re

from werkzeug.security import generate_password_hash

from ..db import ahora
from ..domain.errores import ReglaNegocioError
from ..domain.estados import ROLES

CORREO_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

BASE = ("SELECT u.*, r.nombre AS rol FROM usuarios u JOIN roles r ON r.id = u.rol_id ")


def obtener(db, uid):
    return db.execute(BASE + "WHERE u.id = ?", (uid,)).fetchone()


def obtener_por_correo(db, correo):
    return db.execute(BASE + "WHERE u.correo = ?", (correo.strip().lower(),)).fetchone()


def listar(db):
    return db.execute(BASE + "ORDER BY u.activo DESC, u.nombre").fetchall()


def funcionarios_activos(db):
    """Funcionarios con su carga de trabajo (solicitudes abiertas asignadas)."""
    return db.execute(
        "SELECT u.id, u.nombre, "
        " (SELECT COUNT(*) FROM solicitudes s WHERE s.responsable_id = u.id "
        "  AND s.estado IN ('ASIGNADA','EN_PROCESO','REABIERTA')) AS abiertas "
        "FROM usuarios u JOIN roles r ON r.id = u.rol_id "
        "WHERE r.nombre = 'funcionario' AND u.activo = 1 ORDER BY u.nombre").fetchall()


def validar_password(clave):
    if len(clave) < 8 or not re.search(r"[A-Za-z]", clave) or not re.search(r"\d", clave):
        raise ReglaNegocioError(
            "La contraseña debe tener al menos 8 caracteres, con letras y números.")


def _validar_datos(db, nombre, correo, rol, uid=None):
    errores = []
    if len(nombre) < 3:
        errores.append("El nombre debe tener al menos 3 caracteres.")
    if not CORREO_RE.match(correo):
        errores.append("Ingrese un correo válido.")
    if rol not in ROLES:
        errores.append("Seleccione un rol válido.")
    dup = db.execute("SELECT id FROM usuarios WHERE correo = ?", (correo,)).fetchone()
    if dup and dup["id"] != uid:
        errores.append("Ya existe un usuario con ese correo.")
    if errores:
        raise ReglaNegocioError(" ".join(errores))


def _rol_id(db, rol):
    return db.execute("SELECT id FROM roles WHERE nombre = ?", (rol,)).fetchone()["id"]


def crear(db, nombre, correo, clave, rol):
    nombre, correo = (nombre or "").strip(), (correo or "").strip().lower()
    _validar_datos(db, nombre, correo, rol)
    validar_password(clave or "")
    cur = db.execute(
        "INSERT INTO usuarios(nombre, correo, password_hash, rol_id, activo, creado_en) "
        "VALUES (?,?,?,?,1,?)",
        (nombre, correo, generar_hash(clave), _rol_id(db, rol), ahora()))
    db.commit()
    return cur.lastrowid


def generar_hash(clave):
    return generate_password_hash(clave)


def actualizar(db, actor, uid, nombre, correo, rol, activo, clave=""):
    nombre, correo = (nombre or "").strip(), (correo or "").strip().lower()
    _validar_datos(db, nombre, correo, rol, uid)
    if uid == actor["id"] and (rol != actor["rol"] or not activo):
        raise ReglaNegocioError(
            "No puede cambiar su propio rol ni desactivar su propia cuenta.")
    if clave:
        validar_password(clave)
        db.execute("UPDATE usuarios SET password_hash = ? WHERE id = ?", (generar_hash(clave), uid))
    db.execute("UPDATE usuarios SET nombre=?, correo=?, rol_id=?, activo=? WHERE id=?",
               (nombre, correo, _rol_id(db, rol), 1 if activo else 0, uid))
    db.commit()
