"""Ciclo de vida de una solicitud (patrón State).

REGISTRADA -> ASIGNADA -> EN_PROCESO -> RESUELTA -> CERRADA
Estados adicionales: RECHAZADA y REABIERTA (condiciones definidas abajo).

Cada estado es un objeto que conoce sus transiciones válidas y quién puede
ejecutarlas, de modo que las reglas de negocio no se dispersan en las rutas.
"""

ADMIN, ESTUDIANTE, FUNCIONARIO, SUPERVISOR = (
    "administrador", "estudiante", "funcionario", "supervisor")
ROLES = (ADMIN, ESTUDIANTE, FUNCIONARIO, SUPERVISOR)
PRIORIDADES = ("baja", "media", "alta", "urgente")
FLUJO = ("REGISTRADA", "ASIGNADA", "EN_PROCESO", "RESUELTA", "CERRADA")
ESTADOS = FLUJO + ("RECHAZADA", "REABIERTA")

ETIQUETAS = {
    "ASIGNADA": "Asignar responsable",
    "EN_PROCESO": "Iniciar atención",
    "RESUELTA": "Marcar como resuelta",
    "CERRADA": "Cerrar solicitud",
    "RECHAZADA": "Rechazar",
    "REABIERTA": "Reabrir",
}
# Dato adicional que exige cada transición
REQUIERE = {"ASIGNADA": "responsable", "RESUELTA": "solucion",
            "RECHAZADA": "motivo", "REABIERTA": "motivo"}


def es_gestor(u):
    return u["rol"] in (ADMIN, SUPERVISOR)


def es_responsable(u, s):
    return u["rol"] == FUNCIONARIO and s["responsable_id"] == u["id"]


def es_solicitante(u, s):
    return u["rol"] == ESTUDIANTE and s["solicitante_id"] == u["id"]


class Estado:
    nombre = ""
    destinos = ()

    def puede_ir_a(self, destino):
        return destino in self.destinos

    def autoriza(self, usuario, sol, destino):
        """¿Puede `usuario` llevar `sol` al estado `destino`?"""
        if destino == "ASIGNADA":                      # solo usuarios autorizados asignan
            return es_gestor(usuario)
        if destino in ("EN_PROCESO", "RESUELTA"):      # atiende el responsable
            return es_responsable(usuario, sol)
        if destino == "CERRADA":                       # confirma el solicitante o gestión
            return es_gestor(usuario) or es_solicitante(usuario, sol)
        if destino == "RECHAZADA":
            return es_gestor(usuario) or es_responsable(usuario, sol)
        if destino == "REABIERTA":                     # reapertura autorizada
            return es_gestor(usuario) or (
                es_solicitante(usuario, sol) and self.nombre == "RESUELTA")
        return False


class Registrada(Estado):
    nombre, destinos = "REGISTRADA", ("ASIGNADA", "RECHAZADA")


class Asignada(Estado):
    nombre, destinos = "ASIGNADA", ("EN_PROCESO", "RECHAZADA")


class EnProceso(Estado):
    nombre, destinos = "EN_PROCESO", ("RESUELTA", "RECHAZADA")


class Resuelta(Estado):
    nombre, destinos = "RESUELTA", ("CERRADA", "REABIERTA")


class Cerrada(Estado):
    nombre, destinos = "CERRADA", ("REABIERTA",)


class Rechazada(Estado):
    nombre, destinos = "RECHAZADA", ("REABIERTA",)


class Reabierta(Estado):
    nombre, destinos = "REABIERTA", ("ASIGNADA", "EN_PROCESO", "RECHAZADA")


_ESTADOS = {c.nombre: c() for c in (
    Registrada, Asignada, EnProceso, Resuelta, Cerrada, Rechazada, Reabierta)}


def obtener_estado(nombre):
    return _ESTADOS[nombre]
