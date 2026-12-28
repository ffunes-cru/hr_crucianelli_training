"""@file
Programa anual de capacitación (F09-20): los cursos previstos para un año y su aprobación por Dirección.

Dirección aprueba el programa al comienzo del año, antes de que empiecen los cursos, y después cada curso que se
agrega. Un curso sin aprobar no puede empezar (`hr.course.schedule`).
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain

## Grupo que aprueba el programa anual y los cursos agregados.
APPROVER_GROUP = "hr_crucianelli_training.group_training_approver"


class HrTrainingProgram(models.Model):
    """Programa de un año. Es uno solo para todas las empresas, como el catálogo de cursos."""

    _name = "hr.training.program"
    _description = "Programa anual de capacitación (F09-20)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "year desc"
    _rec_name = "year"

    ## Campos que solo cambian los botones: quien edita el programa no puede aprobarse a sí mismo.
    _APPROVAL_FIELDS = {"state", "approved_by", "approved_on"}

    year = fields.Char(
        string="Año", required=True, tracking=True, default=lambda self: str(fields.Date.context_today(self).year))
    state = fields.Selection(
        [("draft", "En preparación"), ("to_approve", "Para aprobar"), ("approved", "Aprobado")],
        string="Estado", default="draft", required=True, readonly=True, copy=False, tracking=True)
    approved_by = fields.Many2one("res.users", string="Aprobado por", readonly=True, copy=False)
    approved_on = fields.Datetime(string="Aprobado el", readonly=True, copy=False)
    schedule_ids = fields.One2many("hr.course.schedule", "program_id", string="Cursos programados")
    schedule_count = fields.Integer(string="Cursos", compute="_compute_counts")
    pending_count = fields.Integer(string="Sin aprobar", compute="_compute_counts")
    note = fields.Text(string="Observaciones")

    _year_uniq = models.Constraint("unique(year)", "Ya hay un programa de ese año.")

    @api.depends("schedule_ids.approved_on", "schedule_ids.state")
    def _compute_counts(self):
        """Cursos del programa y cuántos esperan la aprobación de Dirección, sin los cancelados."""
        for program in self:
            schedules = program.schedule_ids.filtered(lambda s: s.state != "cancelled")
            program.schedule_count = len(schedules)
            program.pending_count = len(schedules.filtered(lambda s: not s.approved_on))

    @api.constrains("year")
    def _check_year(self):
        """@throws ValidationError Año que no son cuatro números."""
        for program in self:
            if not (program.year.isascii() and program.year.isdigit() and len(program.year) == 4):
                raise ValidationError(self.env._("El año va con cuatro números, por ejemplo 2027."))

    @api.model_create_multi
    def create(self, vals_list):
        """Crea el programa y suma los cursos ya programados para ese año que no estaban en ninguno.

        @param vals_list Lista de diccionarios de valores.
        @return Los programas creados.
        @throws AccessError Si se intenta crear ya aprobado.
        """
        for vals in vals_list:
            self._check_approval_fields(vals)
        programs = super().create(vals_list)
        for program in programs:
            self.env["hr.course.schedule"].search(
                Domain("program_id", "=", False)
                & Domain("planned_date", ">=", f"{program.year}-01-01")
                & Domain("planned_date", "<=", f"{program.year}-12-31")).program_id = program
        return programs

    def write(self, vals):
        """@param vals Valores a escribir.
        @return True.
        @throws AccessError Si se intenta cambiar la aprobación sin los botones.
        """
        self._check_approval_fields(vals)
        return super().write(vals)

    @api.model
    def _check_approval_fields(self, vals):
        """@param vals Valores que se quieren guardar.
        @throws AccessError Si tocan la aprobación y no viene de un botón.
        """
        touched = {name for name in self._APPROVAL_FIELDS & set(vals) if vals[name] and vals[name] != "draft"}
        if touched and not self.env.su:
            raise AccessError(self.env._("La aprobación del programa se registra con sus botones."))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_approved(self):
        """@throws UserError Si el programa está aprobado: es la evidencia de la aprobación."""
        if any(program.state == "approved" for program in self):
            raise UserError(self.env._("No se puede borrar un programa aprobado."))

    @api.model
    def _check_approver(self):
        """@throws AccessError Si el usuario no tiene el permiso de aprobación."""
        if not (self.env.is_superuser() or self.env.user.has_group(APPROVER_GROUP)):
            raise AccessError(self.env._("Solo Dirección (Aprobación del programa) puede aprobar."))

    def action_request_approval(self):
        """Pasa el programa a Dirección y le deja una actividad a cada persona que puede aprobarlo.

        @throws UserError Si el programa no tiene cursos.
        """
        self.check_access("write")
        for program in self.filtered(lambda p: p.state == "draft"):
            if not program.schedule_count:
                raise UserError(self.env._("El programa %s todavía no tiene cursos.", program.year))
            program.sudo().state = "to_approve"
            for user in self.env.ref(APPROVER_GROUP).sudo().all_user_ids.filtered(lambda u: u.active and not u.share):
                program.activity_schedule(
                    "mail.mail_activity_data_todo", user_id=user.id,
                    summary=self.env._("Aprobar el programa de capacitación %s", program.year))

    def action_approve(self):
        """Aprueba el programa y todos sus cursos no cancelados. Sirve también para los agregados después.

        @throws AccessError Si el usuario no es de Dirección.
        @throws UserError Si el programa todavía está en preparación.
        """
        self._check_approver()
        for program in self.sudo():
            if program.state == "draft":
                raise UserError(self.env._("El programa %s todavía está en preparación.", program.year))
            program.schedule_ids.filtered(
                lambda s: s.state != "cancelled" and not s.approved_on)._set_approved(self.env.user)
            if program.state != "approved":
                program.write({
                    "state": "approved", "approved_by": self.env.user.id, "approved_on": fields.Datetime.now()})
            program.activity_ids.action_done()

    def action_back_to_draft(self):
        """Devuelve a preparación un programa que Dirección todavía no aprobó."""
        self.check_access("write")
        programs = self.filtered(lambda p: p.state == "to_approve").sudo()
        programs.state = "draft"
        programs.activity_ids.unlink()

    def action_open_schedules(self):
        """@return Acción con los cursos del programa en lista, que se puede exportar a Excel."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("hr_crucianelli_training.hr_course_schedule_f0920_action")
        action.update(domain=[("program_id", "=", self.id)], context={"default_program_id": self.id})
        return action
