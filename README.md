# Sistema de gestión de servicios y solicitudes universitarias

Proyecto final de Ingeniería de Software. Centraliza el registro, la asignación, la atención, el
seguimiento y los reportes de solicitudes de estudiantes, con cuatro roles y un ciclo de vida
controlado por reglas de negocio.

## Instalación y uso

Requiere Python 3.10 o superior.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py                      # abre http://127.0.0.1:5000
```

La primera vez se crea `instance/sgsu.db` (SQLite) con roles, categorías, parámetros y datos de demostración.
Para empezar de cero, detenga la aplicación y borre la carpeta `instance/`.

### Usuarios de demostración

| Rol           | Correo                         | Contraseña         |
|---------------|--------------------------------|--------------------|
| Administrador | admin@universidad.edu          | Admin2026*         |
| Supervisor    | supervisor@universidad.edu     | Supervisor2026*    |
| Funcionario   | funcionario1@universidad.edu   | Funcionario2026*   |
| Funcionario   | funcionario2@universidad.edu   | Funcionario2026*   |
| Estudiante    | estudiante1@universidad.edu    | Estudiante2026*    |
| Estudiante    | estudiante2@universidad.edu    | Estudiante2026*    |
| Estudiante    | estudiante3@universidad.edu    | Estudiante2026*    |

Para un despliegue real, defina `SGSU_SEED_DEMO=0` (sin datos de ejemplo), `SGSU_ADMIN_PASSWORD` (contraseña
inicial del administrador) y `SGSU_SECRET_KEY` antes de la primera ejecución, y cambie las contraseñas.

### Pruebas

```bash
python -m unittest discover -s tests -v     # 38 pruebas
```

### Correo opcional
Se activa desde **Parámetros** (`correo_activo = 1`) y requiere `SMTP_HOST` (y opcionalmente `SMTP_PORT`,
`SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`). Sin eso, solo se generan notificaciones internas.

## Qué hace cada rol

- **Administrador**: usuarios y roles, categorías, parámetros (plazos por prioridad, correo); además puede asignar, rechazar y reabrir.
- **Estudiante**: registra solicitudes, consulta solo las suyas, confirma el cierre o reabre una solicitud resuelta.
- **Funcionario**: ve las solicitudes asignadas, inicia la atención, registra observaciones y la solución.
- **Supervisor**: ve todo, asigna y reasigna, y consulta indicadores y reportes (con exportación CSV).

## Trazabilidad con el documento del proyecto

| Requisito | Dónde se cumple |
|-----------|-----------------|
| RF01 Inicio de sesión y acceso por rol | `routes/auth.py`, `security.py` (`login_required`, `roles_requeridos`) |
| RF02 Usuarios y roles | `routes/usuarios.py`, `services/usuarios.py` |
| RF03 Categorías | `routes/categorias.py` |
| RF04 Registrar solicitud | `services/solicitudes.crear` |
| RF05 Estudiante consulta lo suyo | `services/solicitudes._visibilidad`, `puede_ver` |
| RF06 Funcionario consulta lo asignado | ídem |
| RF07 Estado según reglas de negocio | `domain/estados.py`, `solicitudes.transicionar` |
| RF08 Observaciones y solución | `agregar_observacion`, `transicionar` → RESUELTA |
| RF09 Historial | tabla `historial` (inmutable por triggers) |
| RF10 Notificaciones | `services/notificaciones.py` (+ `correo.py` opcional) |
| RF11 Reportes y estadísticas | `services/reportes.py`, `routes/reportes.py` |

**Reglas de negocio** (sección 6): estado inicial Registrada; categoría obligatoria; solo usuarios autorizados
asignan; solución obligatoria para Resuelta; Cerrada inmutable (validado en servicio **y** con trigger en la BD);
cada cambio guarda fecha, usuario y motivo; el estudiante solo ve lo suyo; validación de datos obligatorios.

**Requisitos no funcionales**: contraseñas con hash (scrypt de Werkzeug) y política mínima; protección CSRF;
consultas parametrizadas; bloqueo temporal tras 5 intentos fallidos; claves foráneas y `CHECK` en la BD; arquitectura
por capas; índices para las consultas habituales.

## Ciclo de vida

```mermaid
stateDiagram-v2
    [*] --> REGISTRADA
    REGISTRADA --> ASIGNADA: asignar (supervisor/admin)
    REGISTRADA --> RECHAZADA: rechazar con motivo
    ASIGNADA --> EN_PROCESO: responsable inicia
    ASIGNADA --> RECHAZADA
    EN_PROCESO --> RESUELTA: responsable + solución
    EN_PROCESO --> RECHAZADA
    RESUELTA --> CERRADA: solicitante o gestión
    RESUELTA --> REABIERTA: solicitante o gestión, con motivo
    CERRADA --> REABIERTA: solo supervisor/admin, con motivo
    RECHAZADA --> REABIERTA: solo supervisor/admin, con motivo
    REABIERTA --> ASIGNADA: reasignar
    REABIERTA --> EN_PROCESO
    REABIERTA --> RECHAZADA
```

## Modelo entidad-relación

```mermaid
erDiagram
    ROLES ||--o{ USUARIOS : tiene
    USUARIOS ||--o{ SOLICITUDES : "solicita"
    USUARIOS |o--o{ SOLICITUDES : "es responsable de"
    CATEGORIAS ||--o{ SOLICITUDES : clasifica
    SOLICITUDES ||--|{ HISTORIAL : registra
    SOLICITUDES ||--o{ OBSERVACIONES : contiene
    SOLICITUDES ||--o{ NOTIFICACIONES : genera
    USUARIOS ||--o{ NOTIFICACIONES : recibe
```

## Arquitectura y patrones

Capas: **rutas** (Flask blueprints, solo HTTP) → **servicios** (casos de uso y reglas) → **dominio**
(estados y errores) → **SQLite**. Plantillas Jinja2 como vista.

- **State**: `domain/estados.py` — cada estado conoce sus transiciones válidas y quién las autoriza.
- **Observer**: `eventos.py` + `services/notificaciones.py` — el servicio de solicitudes emite eventos y las
  notificaciones/correo reaccionan sin acoplarse a él.
- **Service Layer**: la lógica vive en `services/`, no en las rutas, y se prueba sin HTTP.

**Justificación tecnológica**: Python + Flask por su curva de aprendizaje y claridad para separar capas;
SQLite por ser relacional, sin instalación y con soporte de `FOREIGN KEY`, `CHECK` y triggers para garantizar
integridad; el servicio no depende de SQLite de forma exclusiva (SQL estándar), por lo que migrar a PostgreSQL
solo requiere cambiar la conexión y algunas funciones de fecha.

## Estructura

```
run.py                  punto de entrada
app/
  __init__.py           fábrica de la aplicación
  schema.sql            esquema relacional, restricciones y triggers
  seed.py               datos base y de demostración
  domain/               estados (State) y errores
  services/             solicitudes, usuarios, notificaciones, reportes, parámetros, correo
  routes/               blueprints HTTP
  templates/, static/   interfaz
tests/test_sgsu.py      pruebas automatizadas
```

## Alcance y decisiones

- Solo los **estudiantes** registran solicitudes (RF04). El documento menciona también a funcionarios como
  solicitantes en la introducción; si el equipo lo desea, basta ampliar la regla en `solicitudes.crear`.
- Los usuarios no se eliminan, se desactivan, para conservar la trazabilidad.
- Se añadieron los estados **Rechazada** y **Reabierta** con condiciones definidas arriba.
