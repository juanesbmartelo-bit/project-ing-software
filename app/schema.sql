-- Esquema relacional del Sistema de Gestión de Servicios y Solicitudes Universitarias
PRAGMA foreign_keys = ON;

CREATE TABLE roles (
  id     INTEGER PRIMARY KEY AUTOINCREMENT,
  nombre TEXT NOT NULL UNIQUE
         CHECK (nombre IN ('administrador','estudiante','funcionario','supervisor'))
);

CREATE TABLE usuarios (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  nombre        TEXT NOT NULL,
  correo        TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  rol_id        INTEGER NOT NULL REFERENCES roles(id),
  activo        INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0,1)),
  creado_en     TEXT NOT NULL
);

CREATE TABLE categorias (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  nombre      TEXT NOT NULL UNIQUE,
  descripcion TEXT NOT NULL DEFAULT '',
  activa      INTEGER NOT NULL DEFAULT 1 CHECK (activa IN (0,1))
);

CREATE TABLE parametros (
  clave       TEXT PRIMARY KEY,
  valor       TEXT NOT NULL,
  descripcion TEXT NOT NULL DEFAULT ''
);

CREATE TABLE solicitudes (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  codigo           TEXT NOT NULL UNIQUE,
  fecha_registro   TEXT NOT NULL,
  solicitante_id   INTEGER NOT NULL REFERENCES usuarios(id),
  categoria_id     INTEGER NOT NULL REFERENCES categorias(id),
  asunto           TEXT NOT NULL,
  descripcion      TEXT NOT NULL,
  prioridad        TEXT NOT NULL CHECK (prioridad IN ('baja','media','alta','urgente')),
  responsable_id   INTEGER REFERENCES usuarios(id),
  estado           TEXT NOT NULL DEFAULT 'REGISTRADA'
                   CHECK (estado IN ('REGISTRADA','ASIGNADA','EN_PROCESO','RESUELTA',
                                     'CERRADA','RECHAZADA','REABIERTA')),
  solucion         TEXT,
  fecha_resolucion TEXT,
  fecha_cierre     TEXT,
  actualizado_en   TEXT NOT NULL,
  -- Integridad: pasado el registro, la solicitud debe tener responsable
  CHECK (estado IN ('REGISTRADA','RECHAZADA','REABIERTA') OR responsable_id IS NOT NULL),
  -- Regla: para estar Resuelta/Cerrada debe existir la solución
  CHECK (estado NOT IN ('RESUELTA','CERRADA') OR (solucion IS NOT NULL AND length(trim(solucion)) > 0))
);

CREATE TABLE historial (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  solicitud_id    INTEGER NOT NULL REFERENCES solicitudes(id),
  fecha           TEXT NOT NULL,
  usuario_id      INTEGER NOT NULL REFERENCES usuarios(id),
  accion          TEXT NOT NULL CHECK (accion IN ('REGISTRO','CAMBIO_ESTADO','REASIGNACION','OBSERVACION')),
  estado_anterior TEXT,
  estado_nuevo    TEXT NOT NULL,
  observacion     TEXT NOT NULL
);

CREATE TABLE observaciones (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  solicitud_id INTEGER NOT NULL REFERENCES solicitudes(id),
  fecha        TEXT NOT NULL,
  usuario_id   INTEGER NOT NULL REFERENCES usuarios(id),
  texto        TEXT NOT NULL
);

CREATE TABLE notificaciones (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  usuario_id   INTEGER NOT NULL REFERENCES usuarios(id),
  solicitud_id INTEGER REFERENCES solicitudes(id),
  mensaje      TEXT NOT NULL,
  leida        INTEGER NOT NULL DEFAULT 0 CHECK (leida IN (0,1)),
  fecha        TEXT NOT NULL
);

CREATE INDEX idx_sol_estado      ON solicitudes(estado);
CREATE INDEX idx_sol_solicitante ON solicitudes(solicitante_id);
CREATE INDEX idx_sol_responsable ON solicitudes(responsable_id);
CREATE INDEX idx_sol_categoria   ON solicitudes(categoria_id);
CREATE INDEX idx_sol_fecha       ON solicitudes(fecha_registro);
CREATE INDEX idx_hist_sol        ON historial(solicitud_id);
CREATE INDEX idx_obs_sol         ON observaciones(solicitud_id);
CREATE INDEX idx_notif_usuario   ON notificaciones(usuario_id, leida);

-- Una solicitud CERRADA no puede modificarse (solo reabrirse, cambiando su estado)
CREATE TRIGGER trg_cerrada_inmutable
BEFORE UPDATE ON solicitudes
WHEN OLD.estado = 'CERRADA' AND NEW.estado = 'CERRADA'
BEGIN
  SELECT RAISE(ABORT, 'Una solicitud CERRADA no puede modificarse');
END;

-- El historial es una traza de auditoría: no se edita ni se borra
CREATE TRIGGER trg_historial_no_update BEFORE UPDATE ON historial
BEGIN SELECT RAISE(ABORT, 'El historial no puede modificarse'); END;
CREATE TRIGGER trg_historial_no_delete BEFORE DELETE ON historial
BEGIN SELECT RAISE(ABORT, 'El historial no puede eliminarse'); END;
