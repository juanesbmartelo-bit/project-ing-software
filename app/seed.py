"""Datos base (siempre) y datos de demostración (opcionales)."""
import os
from datetime import datetime, timedelta

from . import db as basedatos
from .db import ahora
from .domain.estados import ROLES
from .services import parametros, solicitudes as sol, usuarios

CATEGORIAS = (
    ("Certificados y constancias", "Constancias de estudio, notas y certificados"),
    ("Soporte técnico", "Plataformas, correo institucional y equipos"),
    ("Registro académico", "Matrículas, homologaciones y cambios de grupo"),
    ("Bienestar universitario", "Apoyos, becas y orientación"),
    ("Biblioteca", "Préstamos, recursos y accesos"),
    ("Financiera y pagos", "Aranceles, recibos y paz y salvo"),
)


def sembrar_base(db):
    db.executemany("INSERT INTO roles(nombre) VALUES (?)", [(r,) for r in ROLES])
    db.executemany("INSERT INTO parametros(clave, valor, descripcion) VALUES (?,?,?)",
                   parametros.DEFECTO)
    db.executemany("INSERT INTO categorias(nombre, descripcion) VALUES (?,?)", CATEGORIAS)
    clave = os.environ.get("SGSU_ADMIN_PASSWORD", "Admin2026*")
    usuarios.crear(db, "Administrador del sistema", "admin@universidad.edu", clave, "administrador")
    db.commit()


def _u(db, correo):
    return usuarios.obtener_por_correo(db, correo)


def sembrar_demo(db):
    """Usuarios de prueba y solicitudes en distintos estados, con fechas escalonadas."""
    personas = (
        ("Laura Gómez", "estudiante1@universidad.edu", "Estudiante2026*", "estudiante"),
        ("Carlos Pérez", "estudiante2@universidad.edu", "Estudiante2026*", "estudiante"),
        ("Valeria Ruiz", "estudiante3@universidad.edu", "Estudiante2026*", "estudiante"),
        ("Andrés Mejía", "funcionario1@universidad.edu", "Funcionario2026*", "funcionario"),
        ("Marta Salcedo", "funcionario2@universidad.edu", "Funcionario2026*", "funcionario"),
        ("Sofía Villalba", "supervisor@universidad.edu", "Supervisor2026*", "supervisor"),
    )
    for p in personas:
        usuarios.crear(db, *p)
    admin, sup = _u(db, "admin@universidad.edu"), _u(db, "supervisor@universidad.edu")
    e1, e2, e3 = (_u(db, f"estudiante{i}@universidad.edu") for i in (1, 2, 3))
    f1, f2 = _u(db, "funcionario1@universidad.edu"), _u(db, "funcionario2@universidad.edu")
    cat = {c["nombre"]: c["id"] for c in db.execute("SELECT id, nombre FROM categorias")}
    base = datetime.now()

    def en(dias, horas=0):
        basedatos.fijar_reloj(base - timedelta(days=dias) + timedelta(hours=horas))

    try:
        # 1) Ciclo completo, dentro del tiempo
        en(18); s = sol.crear(db, e1, cat["Certificados y constancias"], "Constancia de estudio con notas",
                              "Necesito una constancia con el promedio acumulado para una beca.", "media")
        en(18, 2); sol.asignar(db, sup, s["id"], f1["id"])
        en(18, 5); sol.transicionar(db, f1, s["id"], "EN_PROCESO")
        en(17, 4); sol.transicionar(db, f1, s["id"], "RESUELTA", solucion="Constancia generada y enviada al correo institucional.")
        en(16); sol.transicionar(db, e1, s["id"], "CERRADA", "Recibí el documento, gracias.")
        # 2) Resuelta, esperando cierre
        en(12); s = sol.crear(db, e1, cat["Soporte técnico"], "No puedo ingresar al aula virtual",
                              "Al iniciar sesión aparece error de credenciales aunque la clave es correcta.", "alta")
        en(12, 1); sol.asignar(db, admin, s["id"], f2["id"])
        en(12, 3); sol.transicionar(db, f2, s["id"], "EN_PROCESO")
        en(12, 9); sol.transicionar(db, f2, s["id"], "RESUELTA", solucion="Se restableció la contraseña y se sincronizó el usuario.")
        # 3) En proceso
        en(9); s = sol.crear(db, e2, cat["Registro académico"], "Cambio de grupo en Cálculo II",
                             "Mi horario de trabajo choca con el grupo asignado; solicito cambio al grupo B.", "urgente")
        en(9, 1); sol.asignar(db, sup, s["id"], f1["id"])
        en(9, 4); sol.transicionar(db, f1, s["id"], "EN_PROCESO")
        en(8); sol.agregar_observacion(db, f1, s["id"], "Se consultó con la coordinación, hay cupo en el grupo B.")
        # 4) Registrada
        en(7); sol.crear(db, e2, cat["Biblioteca"], "Acceso a base de datos de ingeniería",
                         "No tengo acceso remoto a las bases de datos desde fuera del campus.", "baja")
        # 5) Cerrada fuera de tiempo
        en(6); s = sol.crear(db, e3, cat["Financiera y pagos"], "Recibo de matrícula duplicado",
                             "Me generaron dos recibos de matrícula y solo debo pagar uno.", "alta")
        en(6, 2); sol.asignar(db, sup, s["id"], f2["id"])
        en(6, 6); sol.transicionar(db, f2, s["id"], "EN_PROCESO")
        en(4); sol.transicionar(db, f2, s["id"], "RESUELTA", solucion="Se anuló el recibo duplicado y se emitió uno nuevo.")
        en(4, 6); sol.transicionar(db, e3, s["id"], "CERRADA")
        # 6) Asignada
        en(5); s = sol.crear(db, e1, cat["Bienestar universitario"], "Orientación para beca de alimentación",
                             "Quisiera conocer los requisitos y fechas de la beca de alimentación.", "media")
        en(5, 1); sol.asignar(db, sup, s["id"], f1["id"])
        # 7) Rechazada
        en(4); s = sol.crear(db, e2, cat["Soporte técnico"], "Falla en el aula virtual (repetida)",
                             "Reporto de nuevo el problema de acceso al aula virtual.", "media")
        en(4, 2); sol.transicionar(db, sup, s["id"], "RECHAZADA", "Duplicada: ya existe una solicitud en curso para este caso.")
        # 8) Reabierta y en atención nuevamente
        en(3); s = sol.crear(db, e3, cat["Certificados y constancias"], "Certificado de buena conducta",
                             "Requiero el certificado de buena conducta para un trámite de intercambio.", "baja")
        en(3, 1); sol.asignar(db, admin, s["id"], f2["id"])
        en(3, 3); sol.transicionar(db, f2, s["id"], "EN_PROCESO")
        en(2); sol.transicionar(db, f2, s["id"], "RESUELTA", solucion="Certificado emitido con fecha del mes en curso.")
        en(2, 4); sol.transicionar(db, e3, s["id"], "REABIERTA", "El certificado no incluye el sello de la facultad.")
        en(2, 6); sol.asignar(db, sup, s["id"], f1["id"])
        en(1); sol.transicionar(db, f1, s["id"], "EN_PROCESO")
        # 9) y 10) Registradas recientes
        en(1); sol.crear(db, e1, cat["Registro académico"], "Error en nota del parcial de Física",
                         "La nota publicada no coincide con la que aparece en la hoja de resultados.", "urgente")
        en(0, -3); sol.crear(db, e3, cat["Soporte técnico"], "Correo institucional lleno",
                             "Mi buzón está lleno y no puedo recibir mensajes de los docentes.", "urgente")
    finally:
        basedatos.fijar_reloj(None)
    db.commit()
