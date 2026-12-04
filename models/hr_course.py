"""@file
Curso del programa de capacitación (`hr.course`, del módulo `hr_course` de OCA) con los datos del F09-20 que
identifican al curso: código, modalidad, sectores a los que apunta y duración.

Las fechas, los participantes y la eficacia son de cada edición (`hr.course.schedule`) y llegan en los pasos
siguientes de la fase 4.
"""
from odoo import api, fields, models

## Modalidades de un curso, como en la app de Gestión de Personas.
MODALITIES = [
    ("in_person", "Presencial"),
    ("live_online", "Virtual sincrónica"),
    ("self_paced", "Virtual autogestionada"),
]


class HrCourse(models.Model):
    """Curso con código único, modalidad, sectores destinatarios y duración en horas."""

    _inherit = "hr.course"
    _order = "code, name"

    code = fields.Char(
        string="Código", tracking=True, copy=False, index=True,
        help="Código del curso en el programa de capacitación (F09-20), por ejemplo C12. No se repite.",
    )
    modality = fields.Selection(MODALITIES, string="Modalidad", default="in_person", required=True, tracking=True)
    department_ids = fields.Many2many(
        "hr.department", "hr_course_department_rel", "course_id", "department_id", string="Sectores",
        help="Sectores a los que apunta el curso. Vacío: es para todos.",
    )
    duration_hours = fields.Float(
        string="Duración (horas)", tracking=True,
        help="Horas que lleva el curso. Cada edición puede registrar después las horas reales por persona.",
    )

    _code_uniq = models.UniqueIndex("(code) WHERE code IS NOT NULL AND code <> ''", "Ya hay un curso con ese código.")
    _duration_hours_positive = models.Constraint(
        "CHECK(duration_hours >= 0)", "La duración no puede ser negativa.")

    @api.depends("code", "name")
    def _compute_display_name(self):
        """Muestra el código delante del nombre: `[C12] Soldadura MIG`."""
        for course in self:
            course.display_name = f"[{course.code}] {course.name}" if course.code else course.name

    @api.model
    def _search_display_name(self, operator, value):
        """Busca por código o por nombre.

        @param operator Operador de la búsqueda.
        @param value Texto buscado.
        @return Dominio sobre `code` y `name`.
        """
        if operator in ("ilike", "like", "=", "=ilike", "=like") and value:
            return ["|", ("code", operator, value), ("name", operator, value)]
        return super()._search_display_name(operator, value)

    @api.model_create_multi
    def create(self, vals_list):
        """Guarda el código sin espacios y en mayúsculas.

        @param vals_list Lista de diccionarios de valores.
        @return Los cursos creados.
        """
        for vals in vals_list:
            if vals.get("code"):
                vals["code"] = vals["code"].strip().upper()
        return super().create(vals_list)

    def write(self, vals):
        """Guarda el código sin espacios y en mayúsculas.

        @param vals Valores a escribir.
        @return True.
        """
        if vals.get("code"):
            vals = dict(vals, code=vals["code"].strip().upper())
        return super().write(vals)
