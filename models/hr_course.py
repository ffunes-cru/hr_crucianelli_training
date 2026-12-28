"""@file
Curso del programa de capacitación (`hr.course`, del módulo `hr_course` de OCA) con los datos del F09-20 que
identifican al curso: código, modalidad, sectores a los que apunta, duración y cómo se mide su eficacia.

Las fechas, los participantes y el resultado de la eficacia son de cada edición (`hr.course.schedule`).
"""
from odoo import api, fields, models

## Modalidades de un curso, como en la app de Gestión de Personas.
MODALITIES = [
    ("in_person", "Presencial"),
    ("live_online", "Virtual sincrónica"),
    ("self_paced", "Virtual autogestionada"),
]

## Formas de medir la eficacia. Un curso puede combinar varias; sin ninguna, no aplica.
EFFECTIVENESS_KINDS = [
    ("exam", "Examen"),
    ("on_the_job", "En el puesto"),
    ("indicators", "Indicadores"),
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

    effectiveness_exam = fields.Boolean(
        string="Examen", tracking=True, help="La mide el instructor a partir del resultado del examen.")
    effectiveness_on_the_job = fields.Boolean(
        string="En el puesto", tracking=True, help="La mide el responsable del sector.")
    effectiveness_indicators = fields.Boolean(
        string="Indicadores", tracking=True, help="La mide el responsable del sector con un indicador.")
    effectiveness_days = fields.Integer(
        string="Medir a los (días)", help="Días desde que termina el curso para medir. Cero: apenas se completa.")
    effectiveness_method = fields.Char(string="Medición de la eficacia", compute="_compute_effectiveness_method")

    _code_uniq = models.UniqueIndex("(code) WHERE code IS NOT NULL AND code <> ''", "Ya hay un curso con ese código.")
    _duration_hours_positive = models.Constraint(
        "CHECK(duration_hours >= 0)", "La duración no puede ser negativa.")

    _effectiveness_days_positive = models.Constraint(
        "CHECK(effectiveness_days >= 0)", "Los días no pueden ser negativos.")

    def _effectiveness_kinds(self):
        """@return Lista con los métodos de medición elegidos para el curso."""
        self.ensure_one()
        return [kind for kind, _label in EFFECTIVENESS_KINDS if self[f"effectiveness_{kind}"]]

    @api.depends("effectiveness_exam", "effectiveness_on_the_job", "effectiveness_indicators")
    def _compute_effectiveness_method(self):
        """Métodos en una línea, como en el F09-20; «No aplica» si no se mide."""
        labels = dict(EFFECTIVENESS_KINDS)
        for course in self:
            course.effectiveness_method = ", ".join(
                labels[kind] for kind in course._effectiveness_kinds()) or self.env._("No aplica")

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
