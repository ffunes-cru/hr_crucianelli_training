"""@file
Tests del paso 1 de capacitaciones: datos del curso y quién ve qué.

Cada persona ve sólo su formación (regla de `hr_course`), el Responsable de sector la de sus sectores, y el
Coordinador de Capacitación y RR. HH. todo.
"""
from psycopg2 import IntegrityError

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestTraining(TransactionCase):
    """Curso con código y acceso por rol a ediciones y participantes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Department = cls.env["hr.department"]
        cls.produccion = Department.create({"name": "Producción"})
        cls.soldadura = Department.create({"name": "Soldadura", "parent_id": cls.produccion.id})
        cls.calidad = Department.create({"name": "Calidad"})
        cls.pintura = Department.create({"name": "Pintura"})

        cls.empleado_user = new_test_user(cls.env, login="operario_soldadura", groups="base.group_user")
        cls.coordinador = new_test_user(
            cls.env, login="coordinador_capacitacion", groups="hr_crucianelli_training.group_training_coordinator")
        cls.responsable = new_test_user(
            cls.env, login="responsable_produccion", groups="hr_crucianelli.group_sector_manager")
        cls.responsable.hr_sector_ids = cls.produccion
        cls.rrhh = new_test_user(cls.env, login="rrhh_oficial", groups="hr.group_hr_user")

        Employee = cls.env["hr.employee"]
        cls.soldador = Employee.create({
            "name": "Soldador", "department_id": cls.soldadura.id, "user_id": cls.empleado_user.id})
        cls.inspector = Employee.create({"name": "Inspector", "department_id": cls.calidad.id})
        # Pintura es su sector principal y Producción uno adicional: también cuenta para el responsable
        cls.pintor = Employee.create({
            "name": "Pintor", "department_id": cls.pintura.id,
            "additional_department_ids": [(6, 0, cls.produccion.ids)]})
        cls.autoriza = Employee.create({"name": "Quien autoriza"})

        cls.categoria = cls.env["hr.course.category"].create({"name": "Seguridad"})
        cls.curso = cls.env["hr.course"].create({
            "name": "Uso de matafuegos", "code": " c12 ", "category_id": cls.categoria.id,
            "modality": "in_person", "duration_hours": 2.5, "department_ids": [(6, 0, cls.produccion.ids)]})
        cls.edicion = cls.env["hr.course.schedule"].create({
            "name": "Matafuegos marzo", "course_id": cls.curso.id, "cost": 0, "authorized_by": cls.autoriza.id,
            "attendant_ids": [(6, 0, (cls.soldador | cls.inspector | cls.pintor).ids)]})
        cls.edicion._set_approved(cls.env.user)
        cls.edicion.draft2waiting()
        cls.edicion.waiting2inprogress()
        cls.participantes = cls.edicion.course_attendee_ids

    def _participantes(self, user):
        return self.env["hr.course.attendee"].with_user(user).search([]).mapped("employee_id")

    def test_codigo_normalizado_y_en_el_nombre(self):
        self.assertEqual(self.curso.code, "C12")
        self.assertEqual(self.curso.display_name, "[C12] Uso de matafuegos")
        self.assertEqual(self.env["hr.course"].name_search("c12")[0][0], self.curso.id)
        self.assertEqual(self.env["hr.course"].name_search("matafuegos")[0][0], self.curso.id)

    @mute_logger("odoo.sql_db")
    def test_codigo_no_se_repite(self):
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env["hr.course"].create({"name": "Otro", "code": "C12", "category_id": self.categoria.id})

    def test_varios_cursos_sin_codigo(self):
        cursos = self.env["hr.course"].create([
            {"name": "Sin código 1", "category_id": self.categoria.id},
            {"name": "Sin código 2", "category_id": self.categoria.id, "code": ""}])
        self.assertEqual(len(cursos), 2)
        self.assertEqual(cursos[0].display_name, "Sin código 1")

    def test_cada_persona_ve_solo_su_formacion(self):
        self.assertEqual(self._participantes(self.empleado_user), self.soldador)
        ajeno = self.participantes.filtered(lambda p: p.employee_id == self.inspector)
        with self.assertRaises(AccessError):
            ajeno.with_user(self.empleado_user).read(["result"])
        with self.assertRaises(AccessError):
            self.participantes.filtered(lambda p: p.employee_id == self.soldador).with_user(
                self.empleado_user).write({"result": "passed"})

    def test_responsable_ve_la_gente_de_sus_sectores(self):
        """Producción incluye Soldadura (subsector) y al pintor (sector adicional); Calidad no."""
        self.assertEqual(self._participantes(self.responsable), self.soldador | self.pintor)
        self.assertEqual(self.env["hr.course.schedule"].with_user(self.responsable).search([]), self.edicion)
        with self.assertRaises(AccessError):
            self.participantes.with_user(self.responsable).write({"result": "passed"})

    def test_responsable_sin_gente_en_la_edicion_no_la_ve(self):
        self.responsable.hr_sector_ids = self.env["hr.department"].create({"name": "Logística"})
        self.assertFalse(self._participantes(self.responsable))
        self.assertFalse(self.env["hr.course.schedule"].with_user(self.responsable).search([]))

    def test_rrhh_ve_todo_y_no_edita(self):
        self.assertEqual(self._participantes(self.rrhh), self.soldador | self.inspector | self.pintor)
        with self.assertRaises(AccessError):
            self.curso.with_user(self.rrhh).write({"name": "Otro nombre"})

    def test_coordinador_gestiona_todo(self):
        self.assertEqual(self._participantes(self.coordinador), self.soldador | self.inspector | self.pintor)
        Course = self.env["hr.course"].with_user(self.coordinador)
        curso = Course.create({"name": "5S", "code": "C13", "category_id": self.categoria.id})
        edicion = self.env["hr.course.schedule"].with_user(self.coordinador).create({
            "name": "5S abril", "course_id": curso.id, "cost": 0, "authorized_by": self.autoriza.id,
            "attendant_ids": [(6, 0, self.soldador.ids)]})
        edicion.sudo()._set_approved(self.env.user)
        edicion.draft2waiting()
        edicion.waiting2inprogress()
        edicion.inprogress2validation()
        edicion.course_attendee_ids.result = "passed"
        edicion.validation2complete()
        self.assertEqual(edicion.state, "completed")

    def test_coordinador_no_ve_datos_privados_del_empleado(self):
        """Elige participantes por nombre, pero la ficha del empleado sigue cerrada para él."""
        self.assertEqual(self.soldador.with_user(self.coordinador).read(["name"])[0]["name"], "Soldador")
        with self.assertRaises(AccessError):
            self.soldador.with_user(self.coordinador).read(["cuil"])
        with self.assertRaises(AccessError):
            self.soldador.with_user(self.coordinador).write({"name": "Otro"})

    def test_empleado_no_crea_ediciones(self):
        with self.assertRaises(AccessError):
            self.env["hr.course.schedule"].with_user(self.empleado_user).create({
                "name": "Por mi cuenta", "course_id": self.curso.id, "cost": 0,
                "authorized_by": self.autoriza.id})
