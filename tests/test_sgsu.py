"""Pruebas del sistema: reglas de negocio, control de acceso, historial, notificaciones y reportes.
Ejecutar:  python -m unittest discover -s tests -v
"""
import os
import sqlite3
import tempfile
import unittest

from app import create_app
from app.db import get_db
from app.domain.errores import PermisoError, ReglaNegocioError
from app.services import notificaciones as notif, reportes, solicitudes as sol, usuarios


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = create_app({"DATABASE": os.path.join(self.dir.name, "t.db"),
                               "TESTING": True, "SEED_DEMO": False, "CSRF_ACTIVO": False})
        self.ctx = self.app.app_context()
        self.ctx.push()
        self.db = get_db()
        mk = lambda n, rol: usuarios.obtener(self.db, usuarios.crear(
            self.db, n, f"{n.lower()}@u.edu", "Clave1234", rol))
        self.admin = usuarios.obtener_por_correo(self.db, "admin@universidad.edu")
        self.est, self.est2 = mk("Ana", "estudiante"), mk("Beto", "estudiante")
        self.fun, self.fun2 = mk("Fabio", "funcionario"), mk("Flor", "funcionario")
        self.sup = mk("Sara", "supervisor")
        self.cat = self.db.execute("SELECT id FROM categorias LIMIT 1").fetchone()["id"]

    def tearDown(self):
        self.ctx.pop()
        self.dir.cleanup()

    def nueva(self, solicitante=None, prioridad="media"):
        return sol.crear(self.db, solicitante or self.est, self.cat, "Asunto de prueba",
                         "Descripción suficientemente larga.", prioridad)

    def hasta_en_proceso(self):
        s = self.nueva()
        sol.asignar(self.db, self.sup, s["id"], self.fun["id"])
        return sol.transicionar(self.db, self.fun, s["id"], "EN_PROCESO")

    def hasta_cerrada(self):
        s = self.hasta_en_proceso()
        sol.transicionar(self.db, self.fun, s["id"], "RESUELTA", solucion="Se resolvió el caso.")
        return sol.transicionar(self.db, self.est, s["id"], "CERRADA")


class TestRegistro(Base):
    def test_estado_inicial_y_codigo(self):
        s = self.nueva()
        self.assertEqual(s["estado"], "REGISTRADA")
        self.assertRegex(s["codigo"], r"^SOL-\d{4}-\d{4}$")
        self.assertIsNone(s["responsable_id"])

    def test_datos_obligatorios(self):
        for kw in ({"asunto": "ab"}, {"descripcion": "corta"}, {"prioridad": "nula"}, {"categoria_id": 9999}):
            datos = dict(categoria_id=self.cat, asunto="Asunto válido", descripcion="Descripción válida larga",
                         prioridad="alta") | kw
            with self.assertRaises(ReglaNegocioError):
                sol.crear(self.db, self.est, **datos)

    def test_toda_solicitud_requiere_categoria_activa(self):
        self.db.execute("UPDATE categorias SET activa = 0 WHERE id = ?", (self.cat,)); self.db.commit()
        with self.assertRaises(ReglaNegocioError):
            self.nueva()

    def test_solo_estudiante_registra(self):
        for u in (self.fun, self.sup, self.admin):
            with self.assertRaises(PermisoError):
                sol.crear(self.db, u, self.cat, "Asunto válido", "Descripción válida larga", "baja")

    def test_registro_genera_historial_y_notifica_a_gestores(self):
        s = self.nueva()
        self.assertEqual(len(sol.historial(self.db, s["id"])), 1)
        self.assertEqual(notif.no_leidas(self.db, self.sup["id"]), 1)
        self.assertEqual(notif.no_leidas(self.db, self.admin["id"]), 1)
        self.assertEqual(notif.no_leidas(self.db, self.fun["id"]), 0)


class TestCicloDeVida(Base):
    def test_flujo_completo(self):
        s = self.hasta_cerrada()
        self.assertEqual(s["estado"], "CERRADA")
        estados = [h["estado_nuevo"] for h in sol.historial(self.db, s["id"])]
        self.assertEqual(estados, ["REGISTRADA", "ASIGNADA", "EN_PROCESO", "RESUELTA", "CERRADA"])

    def test_cada_cambio_guarda_fecha_usuario_y_motivo(self):
        s = self.hasta_cerrada()
        for h in sol.historial(self.db, s["id"]):
            self.assertTrue(h["fecha"] and h["usuario_id"] and h["observacion"].strip())

    def test_transiciones_invalidas(self):
        s = self.nueva()
        for destino in ("EN_PROCESO", "RESUELTA", "CERRADA", "REABIERTA"):
            with self.assertRaises(ReglaNegocioError):
                sol.transicionar(self.db, self.sup, s["id"], destino, solucion="x" * 20)

    def test_resolver_exige_solucion(self):
        s = self.hasta_en_proceso()
        with self.assertRaises(ReglaNegocioError):
            sol.transicionar(self.db, self.fun, s["id"], "RESUELTA", observacion="listo")
        r = sol.transicionar(self.db, self.fun, s["id"], "RESUELTA", solucion="Se corrigió la configuración.")
        self.assertEqual(r["solucion"], "Se corrigió la configuración.")
        self.assertIsNotNone(r["fecha_resolucion"])

    def test_solo_gestores_asignan_y_solo_a_funcionarios(self):
        s = self.nueva()
        for u in (self.est, self.fun):
            with self.assertRaises(ReglaNegocioError):
                sol.asignar(self.db, u, s["id"], self.fun["id"])
        with self.assertRaises(ReglaNegocioError):
            sol.asignar(self.db, self.sup, s["id"], self.est2["id"])   # un estudiante no puede ser responsable
        self.assertEqual(sol.asignar(self.db, self.admin, s["id"], self.fun["id"])["estado"], "ASIGNADA")

    def test_solo_el_responsable_atiende(self):
        s = self.nueva()
        sol.asignar(self.db, self.sup, s["id"], self.fun["id"])
        with self.assertRaises(ReglaNegocioError):
            sol.transicionar(self.db, self.fun2, s["id"], "EN_PROCESO")     # ni siquiera la ve
        with self.assertRaises(PermisoError):
            sol.transicionar(self.db, self.sup, s["id"], "EN_PROCESO")

    def test_reasignacion_conserva_estado_y_registra_historial(self):
        s = self.hasta_en_proceso()
        r = sol.asignar(self.db, self.sup, s["id"], self.fun2["id"], "Sobrecarga del titular")
        self.assertEqual((r["estado"], r["responsable_id"]), ("EN_PROCESO", self.fun2["id"]))
        self.assertEqual(sol.historial(self.db, s["id"])[-1]["accion"], "REASIGNACION")
        self.assertEqual(notif.no_leidas(self.db, self.fun2["id"]), 1)
        with self.assertRaises(ReglaNegocioError):
            sol.asignar(self.db, self.sup, s["id"], self.fun2["id"])        # mismo responsable

    def test_rechazo_y_reapertura_exigen_motivo(self):
        s = self.nueva()
        with self.assertRaises(ReglaNegocioError):
            sol.transicionar(self.db, self.sup, s["id"], "RECHAZADA", "no")
        r = sol.transicionar(self.db, self.sup, s["id"], "RECHAZADA", "Solicitud duplicada")
        self.assertEqual(r["estado"], "RECHAZADA")
        with self.assertRaises(ReglaNegocioError):
            sol.transicionar(self.db, self.sup, s["id"], "REABIERTA", "")
        r = sol.transicionar(self.db, self.sup, s["id"], "REABIERTA", "Se aportó nueva información")
        self.assertEqual(r["estado"], "REABIERTA")

    def test_estudiante_puede_reabrir_resuelta_pero_no_cerrada(self):
        s = self.hasta_en_proceso()
        sol.transicionar(self.db, self.fun, s["id"], "RESUELTA", solucion="Solución aplicada ok.")
        r = sol.transicionar(self.db, self.est, s["id"], "REABIERTA", "No quedó resuelto el problema")
        self.assertEqual(r["estado"], "REABIERTA")
        self.assertIsNone(r["fecha_resolucion"])
        cerrada = self.hasta_cerrada()
        with self.assertRaises(PermisoError):
            sol.transicionar(self.db, self.est, cerrada["id"], "REABIERTA", "Quiero reabrirla")
        self.assertEqual(sol.transicionar(self.db, self.sup, cerrada["id"], "REABIERTA",
                                          "Reapertura autorizada")["estado"], "REABIERTA")

    def test_reabierta_se_reasigna_y_continua(self):
        s = self.hasta_cerrada()
        sol.transicionar(self.db, self.sup, s["id"], "REABIERTA", "Falta documentación")
        sol.asignar(self.db, self.sup, s["id"], self.fun2["id"])
        r = sol.transicionar(self.db, self.fun2, s["id"], "EN_PROCESO")
        self.assertEqual(r["estado"], "EN_PROCESO")


class TestCerradaInmutable(Base):
    def test_no_admite_observaciones_ni_cambios(self):
        s = self.hasta_cerrada()
        with self.assertRaises(ReglaNegocioError):
            sol.agregar_observacion(self.db, self.sup, s["id"], "Nota tardía")
        for destino in ("EN_PROCESO", "RESUELTA", "RECHAZADA", "ASIGNADA"):
            with self.assertRaises(ReglaNegocioError):
                sol.transicionar(self.db, self.sup, s["id"], destino, "x" * 10, "y" * 20, self.fun["id"])
        with self.assertRaises(ReglaNegocioError):
            sol.asignar(self.db, self.sup, s["id"], self.fun2["id"])

    def test_base_de_datos_bloquea_modificacion_directa(self):
        s = self.hasta_cerrada()
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE solicitudes SET asunto = 'alterado' WHERE id = ?", (s["id"],))

    def test_historial_es_inmutable(self):
        s = self.nueva()
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("DELETE FROM historial WHERE solicitud_id = ?", (s["id"],))
        with self.assertRaises(sqlite3.DatabaseError):
            self.db.execute("UPDATE historial SET observacion = 'x' WHERE solicitud_id = ?", (s["id"],))

    def test_integridad_estado_sin_responsable(self):
        s = self.nueva()
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE solicitudes SET estado = 'ASIGNADA' WHERE id = ?", (s["id"],))


class TestVisibilidad(Base):
    def test_estudiante_solo_ve_las_suyas(self):
        a, b = self.nueva(self.est), self.nueva(self.est2)
        ids = {r["id"] for r in sol.listar(self.db, self.est)}
        self.assertEqual(ids, {a["id"]})
        self.assertFalse(sol.puede_ver(self.est, sol.obtener(self.db, b["id"])))
        with self.assertRaises(ReglaNegocioError):
            sol.transicionar(self.db, self.est, b["id"], "REABIERTA", "intento ajeno")

    def test_funcionario_solo_ve_asignadas(self):
        s = self.nueva()
        self.assertEqual(sol.listar(self.db, self.fun), [])
        sol.asignar(self.db, self.sup, s["id"], self.fun["id"])
        self.assertEqual(len(sol.listar(self.db, self.fun)), 1)
        self.assertEqual(sol.listar(self.db, self.fun2), [])

    def test_gestores_ven_todas(self):
        self.nueva(self.est); self.nueva(self.est2)
        self.assertEqual(len(sol.listar(self.db, self.sup)), 2)
        self.assertEqual(len(sol.listar(self.db, self.admin)), 2)

    def test_filtros_no_permiten_inyeccion(self):
        self.nueva()
        r = sol.listar(self.db, self.sup, {"q": "'; DROP TABLE solicitudes;--", "estado": "X' OR '1'='1"})
        self.assertEqual(r, [])
        self.assertEqual(len(sol.listar(self.db, self.sup)), 1)


class TestNotificaciones(Base):
    def test_asignacion_y_cambio_de_estado_notifican(self):
        s = self.nueva()
        sol.asignar(self.db, self.sup, s["id"], self.fun["id"])
        self.assertEqual(notif.no_leidas(self.db, self.fun["id"]), 1)       # responsable
        self.assertEqual(notif.no_leidas(self.db, self.est["id"]), 1)       # solicitante
        sol.transicionar(self.db, self.fun, s["id"], "EN_PROCESO")
        self.assertEqual(notif.no_leidas(self.db, self.est["id"]), 2)
        self.assertEqual(notif.no_leidas(self.db, self.fun["id"]), 1)       # el actor no se auto-notifica

    def test_marcar_leidas_solo_las_propias(self):
        self.nueva()
        n = notif.listar(self.db, self.sup["id"])[0]
        notif.marcar_leida(self.db, self.admin["id"], n["id"])               # otro usuario: sin efecto
        self.assertEqual(notif.no_leidas(self.db, self.sup["id"]), 1)
        notif.marcar_leida(self.db, self.sup["id"], n["id"])
        self.assertEqual(notif.no_leidas(self.db, self.sup["id"]), 0)

    def test_observacion_notifica_al_solicitante(self):
        s = self.hasta_en_proceso()
        antes = notif.no_leidas(self.db, self.est["id"])
        sol.agregar_observacion(self.db, self.fun, s["id"], "Estamos revisando su caso")
        self.assertEqual(notif.no_leidas(self.db, self.est["id"]), antes + 1)
        with self.assertRaises(PermisoError):
            sol.agregar_observacion(self.db, self.est, s["id"], "Comentario del estudiante")


class TestUsuariosYReportes(Base):
    def test_contrasena_segura_y_hash(self):
        for mala in ("corta1", "sololetras", "12345678"):
            with self.assertRaises(ReglaNegocioError):
                usuarios.crear(self.db, "Nuevo", "n@u.edu", mala, "estudiante")
        fila = self.db.execute("SELECT password_hash FROM usuarios WHERE correo = 'ana@u.edu'").fetchone()
        self.assertNotIn("Clave1234", fila["password_hash"])

    def test_correo_unico_y_no_autodesactivacion(self):
        with self.assertRaises(ReglaNegocioError):
            usuarios.crear(self.db, "Otra Ana", "ana@u.edu", "Clave1234", "estudiante")
        with self.assertRaises(ReglaNegocioError):
            usuarios.actualizar(self.db, self.admin, self.admin["id"], "Admin", self.admin["correo"],
                                "administrador", False)

    def test_reportes_cuentan_por_dimension(self):
        self.hasta_cerrada(); self.nueva(prioridad="alta"); self.nueva(self.est2, "urgente")
        r = reportes.generar(self.db, {})
        self.assertEqual((r["total"], r["abiertas"], r["finalizadas"]), (3, 2, 1))
        self.assertEqual({x["clave"]: x["n"] for x in r["por_estado"]}, {"REGISTRADA": 2, "CERRADA": 1})
        self.assertEqual(reportes.generar(self.db, {"prioridad": "urgente"})["total"], 1)
        self.assertEqual(reportes.generar(self.db, {"desde": "2999-01-01"})["total"], 0)
        self.assertEqual(r["cumplimiento"], 100)

    def test_csv_neutraliza_formulas(self):
        sol.crear(self.db, self.est, self.cat, "=HYPERLINK(\"http://x\")", "Descripción larga válida", "baja")
        csv_ = reportes.exportar_csv(sol.listar(self.db, self.sup, {}, limite=None))
        self.assertIn("'=HYPERLINK", csv_)


class TestHTTP(Base):
    def entrar(self, correo, clave):
        c = self.app.test_client()
        c.post("/login", data={"correo": correo, "clave": clave})
        return c

    def test_rutas_exigen_autenticacion(self):
        c = self.app.test_client()
        for ruta in ("/", "/solicitudes/", "/reportes/", "/usuarios/"):
            r = c.get(ruta)
            self.assertEqual(r.status_code, 302)
            self.assertIn("/login", r.headers["Location"])

    def test_control_de_acceso_por_rol(self):
        est = self.entrar("ana@u.edu", "Clave1234")
        for ruta in ("/usuarios/", "/categorias/", "/parametros/", "/reportes/"):
            self.assertEqual(est.get(ruta).status_code, 403, ruta)
        fun = self.entrar("fabio@u.edu", "Clave1234")
        self.assertEqual(fun.get("/solicitudes/nueva").status_code, 403)
        sup = self.entrar("sara@u.edu", "Clave1234")
        self.assertEqual(sup.get("/reportes/").status_code, 200)
        self.assertEqual(sup.get("/usuarios/").status_code, 403)
        adm = self.entrar("admin@universidad.edu", "Admin2026*")
        for ruta in ("/usuarios/", "/categorias/", "/parametros/", "/reportes/"):
            self.assertEqual(adm.get(ruta).status_code, 200, ruta)

    def test_estudiante_recibe_404_en_solicitud_ajena(self):
        s = self.nueva(self.est2)
        self.assertEqual(self.entrar("ana@u.edu", "Clave1234").get(f"/solicitudes/{s['id']}").status_code, 404)
        self.assertEqual(self.entrar("beto@u.edu", "Clave1234").get(f"/solicitudes/{s['id']}").status_code, 200)

    def test_login_incorrecto_y_logout(self):
        c = self.app.test_client()
        self.assertEqual(c.post("/login", data={"correo": "ana@u.edu", "clave": "mala"}).status_code, 401)
        c = self.entrar("ana@u.edu", "Clave1234")
        self.assertEqual(c.get("/").status_code, 200)
        c.post("/logout")
        self.assertEqual(c.get("/").status_code, 302)

    def test_usuario_desactivado_pierde_acceso(self):
        c = self.entrar("ana@u.edu", "Clave1234")
        self.db.execute("UPDATE usuarios SET activo = 0 WHERE correo = 'ana@u.edu'"); self.db.commit()
        self.assertEqual(c.get("/").status_code, 302)
        self.assertEqual(self.app.test_client().post(
            "/login", data={"correo": "ana@u.edu", "clave": "Clave1234"}).status_code, 401)

    def test_flujo_por_http(self):
        est = self.entrar("ana@u.edu", "Clave1234")
        r = est.post("/solicitudes/nueva", data={"categoria_id": self.cat, "asunto": "Constancia urgente",
                     "descripcion": "Necesito la constancia para mañana.", "prioridad": "alta"})
        self.assertEqual(r.status_code, 302)
        sid = int(r.headers["Location"].rstrip("/").split("/")[-1])
        sup = self.entrar("sara@u.edu", "Clave1234")
        sup.post(f"/solicitudes/{sid}/asignar", data={"responsable_id": self.fun["id"]})
        fun = self.entrar("fabio@u.edu", "Clave1234")
        fun.post(f"/solicitudes/{sid}/transicion", data={"destino": "EN_PROCESO"})
        fun.post(f"/solicitudes/{sid}/transicion", data={"destino": "RESUELTA", "solucion": "Constancia enviada."})
        est.post(f"/solicitudes/{sid}/transicion", data={"destino": "CERRADA"})
        self.assertEqual(sol.obtener(self.db, sid)["estado"], "CERRADA")

    def test_csrf_activo_rechaza_post_sin_token(self):
        app = create_app({"DATABASE": os.path.join(self.dir.name, "csrf.db"), "SEED_DEMO": False})
        r = app.test_client().post("/login", data={"correo": "x@u.edu", "clave": "y"})
        self.assertEqual(r.status_code, 400)

    def test_redireccion_abierta_bloqueada(self):
        c = self.app.test_client()
        r = c.post("/login?next=//evil.com", data={"correo": "ana@u.edu", "clave": "Clave1234"})
        self.assertNotIn("evil.com", r.headers["Location"])


if __name__ == "__main__":
    unittest.main()
