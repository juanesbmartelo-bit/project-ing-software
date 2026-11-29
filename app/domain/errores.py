class ReglaNegocioError(Exception):
    """Dato inválido o violación de una regla de negocio."""


class PermisoError(ReglaNegocioError):
    """El usuario no está autorizado para realizar la operación."""
