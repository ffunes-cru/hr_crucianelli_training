"""@file
Tests del programa anual F09-20: aprobación de Dirección, reprogramación con motivo, convocatoria, resultados y
evidencias. Cada paso se hace con el usuario que lo hace en la planta.
"""
import base64

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestPrograma(TransactionCase):
    """Un programa de principio a fin, con Coordinador, Dirección, empleado y responsable de sector."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.coordinador = new_test_user(
            cls.env, login="coord_programa", groups="hr_crucianelli_training.group_training_coordinator")
        cls.direccion = new_test_user(
            cls.env, login="direccion_programa", groups="hr_crucianelli_training.group_training_approver")
        cls.operario = new_test_user(cls.env, login="operario_programa", groups="base.group_user")
        cls.responsable = new_test_user(
            cls.env, login="responsable_programa", groups="hr_crucianelli.group_sector_manager")
        cls.sector = cls.env["hr.department"].create({"name": "Soldadura F09-20"})
        cls.responsable.hr_sector_ids = cls.sector
        cls.persona, cls.otra = cls.env["hr.employee"].create([
            {"name": "Persona Uno", "user_id": cls.operario.id, "department_id": cls.sector.id},
            {"name": "Persona Dos"}])
        cls.curso, cls.agregado = cls.env["hr.course"].create([
            {"name": name, "code": code, "duration_hours": 3,
             "category_id": cls.env["hr.course.category"].create({"name": f"Categoría {code}"}).id}
            for name, code in (("Matafuegos", "P1"), ("Autoelevador", "P2"))])
        cls.programa = cls.env["hr.training.program"].with_user(cls.coordinador).create({
            "year": "2031", "schedule_ids": [(0, 0, {"course_id": cls.curso.id, "planned_date": "2031-03-10"})]})
        cls.edicion = cls.programa.schedule_ids

    def _aprobar(self):
        self.programa.action_request_approval()
        self.programa.with_user(self.direccion).action_approve()

    def _empezar(self):
        self._aprobar()
        self.edicion.draft2waiting()
        self.edicion.attendant_ids = (self.persona | self.otra).ids
        self.edicion.waiting2inprogress()

    def test_direccion_aprueba_el_programa(self):
        self.assertEqual((self.edicion.name, self.programa.pending_count), ("Matafuegos", 1))
        self.edicion.draft2waiting()
        with self.assertRaises(UserError):
            self.edicion.waiting2inprogress()
        self.programa.action_request_approval()
        self.assertIn(self.direccion, self.programa.sudo().activity_ids.user_id)
        with self.assertRaises(AccessError):
            self.programa.action_approve()
        self.programa.with_user(self.direccion).action_approve()
        self.assertEqual((self.programa.state, self.programa.approved_by), ("approved", self.direccion))
        self.assertEqual(self.edicion.approved_by, self.direccion)
        self.assertFalse(self.programa.sudo().activity_ids)
        self.edicion.waiting2inprogress()
        self.assertEqual(self.edicion.state, "in_progress")
        self.assertEqual(self.edicion.start_date, fields.Date.context_today(self.edicion))

    def test_nadie_se_aprueba_por_afuera_de_los_botones(self):
        for record, vals in ((self.programa, {"state": "approved"}), (self.programa, {"approved_by": 1}),
                             (self.edicion, {"approved_on": "2031-01-01"})):
            with self.assertRaises(AccessError):
                record.with_user(self.coordinador).write(vals)
        with self.assertRaises(UserError):
            self.edicion.write({"state": "completed"})
        with self.assertRaises(AccessError):
            self.edicion.create({"course_id": self.curso.id, "state": "completed"})
        with self.assertRaises(AccessError):
            self.edicion.with_user(self.operario).action_approve()

    def test_curso_agregado_durante_el_año(self):
        self._aprobar()
        agregado = self.edicion.create({"course_id": self.agregado.id, "planned_date": "2031-08-01"})
        self.assertEqual(agregado.program_id, self.programa, "Se suma solo al programa del año de su fecha")
        self.assertFalse(agregado.approved_on)
        self.assertEqual(self.programa.pending_count, 1)
        agregado.with_user(self.direccion).action_approve()
        self.assertEqual(agregado.approved_by, self.direccion)
        self.assertEqual(self.programa.pending_count, 0)

    def test_programa_nuevo_toma_los_cursos_sueltos_de_su_año(self):
        suelto = self.edicion.create({"course_id": self.agregado.id, "planned_date": "2032-02-01"})
        self.assertFalse(suelto.program_id)
        programa = self.programa.create({"year": "2032"})
        self.assertEqual(programa.schedule_ids, suelto)
        with self.assertRaises(ValidationError):
            self.programa.create({"year": "32"})

    def test_reprogramar_pide_motivo_y_guarda_el_historial(self):
        self._aprobar()
        with self.assertRaises(UserError):
            self.edicion.planned_date = "2031-04-01"
        with self.assertRaises(UserError):
            self.edicion.course_id = self.agregado
        accion = self.edicion.action_reschedule()
        for fecha, motivo in (("2031-04-01", "Paro de planta"), ("2032-01-15", "Sin instructor")):
            with Form(self.env[accion["res_model"]].with_user(self.coordinador).with_context(
                    **accion["context"])) as form:
                form.date = fecha
                form.reason = motivo
            form.record.action_apply()
        self.assertEqual(self.edicion.planned_date, fields.Date.to_date("2032-01-15"))
        self.assertEqual(self.edicion.original_date, fields.Date.to_date("2031-03-10"))
        self.assertEqual(self.edicion.reschedule_reason, "Sin instructor")
        self.assertEqual(self.edicion.reschedule_ids.user_id, self.coordinador)
        self.assertEqual(self.edicion.program_id, self.programa, "Sigue en el programa que se aprobó")
        self.assertTrue(self.edicion.approved_on)

    def test_exportar_el_f0920(self):
        self.curso.objective = "<p>Usar un matafuego</p>"
        self._aprobar()
        self.direccion.group_ids |= self.env.ref("base.group_allow_export")
        fila = self.edicion.with_user(self.direccion).export_data(
            ["course_code", "name", "course_objective", "planned_date", "approved_by/name"])["datas"][0]
        self.assertEqual(fila[:3], ["P1", "Matafuegos", "Usar un matafuego"])
        self.assertEqual(fila[4], self.direccion.name)

    def test_convocatoria(self):
        self._aprobar()
        self.edicion.draft2waiting()
        self.edicion.attendant_ids = (self.persona | self.otra).ids
        propio = self.edicion.course_attendee_ids.filtered(lambda a: a.employee_id.id == self.persona.id)
        ajeno = self.edicion.course_attendee_ids - propio
        propio.with_user(self.operario).action_confirm()
        self.assertEqual((propio.confirmation, propio.confirmed_by), ("confirmed", self.operario))
        with self.assertRaises(AccessError):
            ajeno.with_user(self.operario).action_confirm()
        with self.assertRaises(AccessError):
            propio.with_user(self.operario).write({"score": 100})
        # Sacar y volver a convocar no duplica ni pierde la respuesta
        self.edicion.attendant_ids = self.otra.ids
        self.assertEqual(self.edicion.course_attendee_ids, ajeno)
        self.edicion.attendant_ids = (self.persona | self.otra).ids
        self.assertEqual(self.edicion.course_attendee_ids, propio | ajeno)
        self.edicion.waiting2inprogress()
        self.assertEqual(self.edicion.course_attendee_ids, propio | ajeno)
        with self.assertRaises(UserError):
            propio.with_user(self.operario).action_decline()

    def test_asistencia_resultado_y_horas(self):
        self._empezar()
        uno, dos = self.edicion.course_attendee_ids.sorted("id")
        uno.attended = True
        self.assertEqual((uno.result, uno.hours), ("pending", 3))
        uno.hours = 2
        uno.write({"result": "passed", "score": 85})
        self.assertEqual((uno.attended, uno.hours), (True, 2))
        dos.result = "absent"
        self.assertEqual((dos.attended, dos.hours), (False, 0))
        self.edicion.all_passed()
        self.assertEqual(dos.result, "absent", "Aprobar a todos no aprueba a los ausentes")
        self.edicion.inprogress2validation()
        self.edicion.validation2complete()
        self.assertEqual(self.edicion.attended_count, 1)
        with self.assertRaises(UserError):
            uno.score = 10

    def test_evidencias_se_ven_con_los_permisos_del_registro(self):
        self._empezar()
        Attachment = self.env["ir.attachment"]
        propio = self.edicion.course_attendee_ids.filtered(lambda a: a.employee_id.id == self.persona.id)
        archivo = Attachment.with_user(self.coordinador).create({
            "name": "examen.txt", "datas": base64.b64encode(b"inventado")})
        propio.evidence_ids = [(4, archivo.id)]
        self.assertEqual((archivo.res_model, archivo.res_id), ("hr.course.attendee", propio.id))
        archivo.invalidate_recordset()
        self.assertEqual(archivo.with_user(self.responsable).name, "examen.txt")
        ajeno = Attachment.create({"name": "ajeno.txt", "datas": base64.b64encode(b"x")})
        propio.sudo().with_user(self.env.user).evidence_ids._link_training_evidence(propio)
        self.env["ir.attachment"].browse(ajeno.id).with_user(self.coordinador)._link_training_evidence(propio)
        self.assertFalse(ajeno.res_id, "Un archivo que subió otro no cambia de dueño")

    def test_pantallas_con_cada_rol(self):
        """Las pantallas abren y guardan con cada usuario, no solo los métodos."""
        self._empezar()
        with Form(self.programa.with_user(self.coordinador)) as form, form.schedule_ids.new() as linea:
            linea.course_id = self.agregado
            linea.planned_date = "2031-09-01"
        self.assertEqual(len(self.programa.schedule_ids), 2)
        with Form(self.edicion.with_user(self.coordinador)) as form, form.course_attendee_ids.edit(0) as linea:
            linea.attended = True
        participante = self.edicion.course_attendee_ids[0]
        for usuario in (self.direccion, self.responsable):
            self.env.invalidate_all()  # cada usuario lee de la base, con sus reglas
            Form(self.programa.with_user(usuario))
            Form(self.edicion.with_user(usuario))
        lista = self.env.ref("hr_crucianelli_training.hr_course_schedule_f0920_list")
        self.edicion.with_user(self.direccion).get_view(lista.id, "list")
        self.env.invalidate_all()
        self.assertFalse(self.edicion.with_user(self.direccion).course_attendee_ids,
                         "Dirección aprueba cursos, no ve los resultados de cada persona")
        Form(participante.with_user(self.coordinador))
