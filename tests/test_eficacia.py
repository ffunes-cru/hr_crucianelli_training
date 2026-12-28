"""@file
Tests de la eficacia: quién mide cada método, combinación de métodos y cierre de RR. HH.
"""
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestEficacia(TransactionCase):
    """Un curso con examen y medición en el puesto, con el usuario de cada rol."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.instructor = new_test_user(cls.env, login="instructor_eficacia", groups="base.group_user")
        cls.coordinador = new_test_user(
            cls.env, login="coord_eficacia", groups="hr_crucianelli_training.group_training_coordinator")
        cls.rrhh = new_test_user(cls.env, login="rrhh_eficacia", groups="hr.group_hr_user")
        cls.responsable, cls.ajeno = (
            new_test_user(cls.env, login=login, groups="hr_crucianelli.group_sector_manager")
            for login in ("resp_eficacia", "resp_ajeno"))
        cls.sector, cls.otro_sector = cls.env["hr.department"].create([
            {"name": "Sector eficacia"}, {"name": "Otro sector eficacia"}])
        cls.responsable.hr_sector_ids = cls.sector
        cls.ajeno.hr_sector_ids = cls.otro_sector
        cls.personas = cls.env["hr.employee"].create([
            {"name": f"Persona {n}", "department_id": cls.sector.id} for n in range(4)])
        cls.curso = cls.env["hr.course"].create({
            "name": "Soldadura", "category_id": cls.env["hr.course.category"].create({"name": "Cat. eficacia"}).id,
            "effectiveness_exam": True, "effectiveness_on_the_job": True, "effectiveness_days": 30})

    def _completar(self, curso=None, personas=None):
        """Dicta el curso: dos aprueban, uno no y uno falta."""
        edicion = self.env["hr.course.schedule"].create({
            "course_id": (curso or self.curso).id, "instructor_ids": [(6, 0, self.instructor.partner_id.ids)],
            "attendant_ids": [(6, 0, (personas or self.personas).ids)]})
        edicion.action_approve()
        edicion.draft2waiting()
        edicion.waiting2inprogress()
        edicion.start_date = "2026-03-01"
        edicion.inprogress2validation()
        for participante, resultado in zip(
                edicion.course_attendee_ids, ("passed", "passed", "failed", "absent"), strict=True):
            participante.result = resultado
        edicion.with_user(self.coordinador).validation2complete()
        return edicion

    def _mediciones(self, edicion):
        lineas = edicion.effectiveness_ids
        return (lineas.filtered(lambda line: line.kind == "exam"),
                lineas.filtered(lambda line: line.kind == "on_the_job"))

    def test_se_arman_al_completar(self):
        edicion = self._completar()
        examen, puesto = self._mediciones(edicion)
        self.assertEqual(len(edicion.effectiveness_ids), 2)
        self.assertEqual(examen.evaluator_id, self.instructor.partner_id)
        self.assertEqual(examen.approval_pct, 66.67, "Aprobados sobre los que rindieron, sin el ausente")
        self.assertEqual(puesto.evaluator_id, self.responsable.partner_id)
        self.assertEqual(str(puesto.due_date), "2026-03-31")
        self.assertEqual(puesto.activity_ids.user_id, self.responsable)
        self.assertEqual(edicion.effectiveness_result, "pending")
        self.assertEqual(edicion.effectiveness_method, "Examen, En el puesto")
        # Corregir un resultado y volver a completar no duplica
        edicion.back2draft()
        edicion.write({"state": "in_validation"})
        edicion.validation2complete()
        self.assertEqual(edicion.effectiveness_ids, examen | puesto)

    def test_sin_metodo_no_aplica(self):
        curso = self.curso.copy({"effectiveness_exam": False, "effectiveness_on_the_job": False})
        edicion = self._completar(curso)
        self.assertFalse(edicion.effectiveness_ids)
        self.assertEqual(edicion.effectiveness_result, "not_applicable")
        with self.assertRaises(UserError):
            edicion.with_user(self.rrhh).action_close_effectiveness()

    def test_gente_de_varios_sectores_la_asigna_rrhh(self):
        self.personas[0].department_id = self.otro_sector
        self.assertFalse(self._mediciones(self._completar())[1].evaluator_id)

    def test_cada_uno_mide_lo_suyo(self):
        edicion = self._completar()
        examen, puesto = self._mediciones(edicion)
        with Form(examen.with_user(self.instructor)) as form:
            form.result = "effective"
        self.assertEqual((examen.recorded_by, bool(examen.date)), (self.instructor, True))
        self.assertFalse(examen.activity_ids)
        with self.assertRaises(AccessError):
            examen.with_user(self.responsable).write({"result": "not_effective"})
        with self.assertRaises(AccessError):
            puesto.with_user(self.instructor).write({"result": "effective"})
        with self.assertRaises(AccessError):
            puesto.with_user(self.ajeno).write({"result": "effective"})
        with self.assertRaises(AccessError):
            puesto.with_user(self.responsable).write({"evaluator_id": self.ajeno.partner_id.id})
        with Form(puesto.with_user(self.responsable)) as form:
            form.result = "partial"
            form.comment = "Falta práctica"
        self.assertEqual(puesto.recorded_by, self.responsable)
        self.assertEqual(edicion.effectiveness_result, "partial")

    def test_el_instructor_ve_su_curso_y_no_los_demas(self):
        edicion = self._completar()
        otra = edicion.copy({"instructor_ids": False})
        self.env.invalidate_all()
        vistas = self.env["hr.course.schedule"].with_user(self.instructor).search([])
        self.assertIn(edicion, vistas)
        self.assertNotIn(otra, vistas)
        self.assertEqual(len(edicion.with_user(self.instructor).course_attendee_ids), 4)
        with self.assertRaises(AccessError):
            edicion.course_attendee_ids[0].with_user(self.instructor).write({"confirmation": "confirmed"})
        Form(edicion.with_user(self.instructor))

    def test_cierra_rrhh_cuando_estan_todas(self):
        edicion = self._completar()
        examen, puesto = self._mediciones(edicion)
        examen.with_user(self.instructor).result = "effective"
        with self.assertRaises(UserError):
            edicion.with_user(self.rrhh).action_close_effectiveness()
        puesto.with_user(self.responsable).result = "effective"
        for usuario in (self.coordinador, self.responsable, self.instructor):
            with self.assertRaises(AccessError):
                edicion.with_user(usuario).action_close_effectiveness()
        with self.assertRaises(AccessError):
            edicion.with_user(self.coordinador).write({"effectiveness_closed_by": self.rrhh.id})
        edicion.with_user(self.rrhh).action_close_effectiveness()
        self.assertEqual(edicion.effectiveness_closed_by, self.rrhh)
        self.assertTrue(edicion.effectiveness_closed_on)
        self.assertEqual(edicion.effectiveness_result, "effective")
        with self.assertRaises(UserError):
            puesto.with_user(self.responsable).result = "not_effective"
        with self.assertRaises(UserError):
            edicion.back2draft()
        edicion.with_user(self.rrhh).action_reopen_effectiveness()
        puesto.with_user(self.responsable).result = "not_effective"
        self.assertEqual(edicion.effectiveness_result, "partial")

    def test_coordinador_edita_desde_el_curso(self):
        edicion = self._completar()
        with Form(edicion.with_user(self.coordinador)) as form, form.effectiveness_ids.edit(1) as linea:
            linea.evaluator_id = self.ajeno.partner_id
        self.assertIn(self.ajeno.partner_id, edicion.effectiveness_ids.evaluator_id)
        self.assertIn(self.ajeno, edicion.effectiveness_ids.activity_ids.user_id)
