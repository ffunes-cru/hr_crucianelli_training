"""@file
Medición de la eficacia de un curso dictado (`hr.course.effectiveness`), punto 7.2 de ISO 9001.

- **Examen:** lo mide el instructor a partir del resultado.
- **En el puesto o con indicadores:** lo mide el responsable del sector, en coordinación con RR. HH.

Un curso puede combinar varias. Cuando están todas, RR. HH. cierra la evaluación (`hr.course.schedule`).
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .hr_course import EFFECTIVENESS_KINDS

## Grupos que preparan las mediciones: definen qué se mide, quién y para cuándo.
MANAGER_GROUPS = ("hr_crucianelli_training.group_training_coordinator", "hr.group_hr_user")


class HrCourseEffectiveness(models.Model):
    """Una medición: qué método, quién mide y con qué resultado."""

    _name = "hr.course.effectiveness"
    _description = "Medición de la eficacia de un curso"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "due_date, id"
    _rec_name = "schedule_id"

    ## Lo que carga quien mide. El resto lo definen RR. HH. y el Coordinador.
    _MEASURE_FIELDS = {"result", "approval_pct", "comment", "date"}

    schedule_id = fields.Many2one(
        "hr.course.schedule", string="Curso", required=True, ondelete="cascade", index=True)
    kind = fields.Selection(EFFECTIVENESS_KINDS, string="Método", required=True, tracking=True)
    evaluator_id = fields.Many2one(
        "res.partner", string="Quién mide", tracking=True,
        help="Se propone el instructor para el examen, y el responsable del sector para lo demás.")
    due_date = fields.Date(string="Fecha prevista")
    result = fields.Selection(
        [("pending", "Pendiente"), ("effective", "Eficaz"), ("partial", "Parcialmente eficaz"),
         ("not_effective", "No eficaz")],
        string="Resultado", default="pending", required=True, tracking=True)
    approval_pct = fields.Float(
        string="% de aprobación", digits=(5, 2),
        help="En un examen se propone con los participantes: aprobados sobre los que rindieron.")
    comment = fields.Text(string="Comentarios")
    date = fields.Date(string="Fecha de medición")
    recorded_by = fields.Many2one("res.users", string="Cargado por", readonly=True, copy=False)
    closed = fields.Boolean(string="Cerrada", compute="_compute_closed")
    can_manage = fields.Boolean(compute="_compute_can_manage")

    _approval_range = models.Constraint(
        "CHECK(approval_pct >= 0 AND approval_pct <= 100)", "El porcentaje va de 0 a 100.")

    @api.depends("schedule_id.effectiveness_closed_on")
    def _compute_closed(self):
        """Si RR. HH. ya cerró la evaluación del curso."""
        for line in self:
            line.closed = bool(line.schedule_id.effectiveness_closed_on)

    @api.depends_context("uid")
    def _compute_can_manage(self):
        """Si el usuario define las mediciones, además de cargar resultados."""
        self.can_manage = self._user_can_manage()

    @api.model
    def _user_can_manage(self):
        """@return True para RR. HH. y el Coordinador de Capacitación."""
        return self.env.su or any(self.env.user.has_group(group) for group in MANAGER_GROUPS)

    @api.model_create_multi
    def create(self, vals_list):
        """@param vals_list Lista de diccionarios de valores.
        @return Las mediciones creadas, con el aviso a quien mide.
        @throws UserError Si la evaluación del curso está cerrada.
        """
        lines = super().create([self._stamp(vals) for vals in vals_list])
        lines._check_open()
        lines._notify_evaluator()
        return lines

    def write(self, vals):
        """Registra quién cargó el resultado y avisa si cambia quién mide.

        @param vals Valores a escribir.
        @return True.
        @throws AccessError Si quien mide cambia algo que no es el resultado.
        @throws UserError Si la evaluación del curso está cerrada.
        """
        own_fields = {name for name in vals if name in self._fields
                      and not name.startswith(("message_", "activity_"))}
        if own_fields:
            self._check_open()
            if own_fields - self._MEASURE_FIELDS and not self._user_can_manage():
                raise AccessError(self.env._("Quien mide carga solo el resultado, la fecha y los comentarios."))
        result = super().write(self._stamp(vals))
        if "evaluator_id" in vals or "due_date" in vals:
            self._notify_evaluator()
        elif vals.get("result", "pending") != "pending":
            self.sudo().activity_ids.action_done()
        return result

    @api.model
    def _stamp(self, vals):
        """Completa fecha y usuario cuando se carga un resultado, y los borra si vuelve a pendiente.

        @param vals Valores a guardar.
        @return Los valores, sin que nadie pueda poner a otro como quien los cargó.
        """
        vals = {name: value for name, value in vals.items() if name != "recorded_by"}
        if "result" not in vals:
            return vals
        if vals["result"] == "pending":
            return dict(vals, recorded_by=False, date=False)
        return dict(vals, recorded_by=self.env.uid, date=vals.get("date") or fields.Date.context_today(self))

    def _check_open(self):
        """@throws UserError Si RR. HH. ya cerró la evaluación."""
        if any(line.schedule_id.sudo().effectiveness_closed_on for line in self):
            raise UserError(self.env._("La evaluación de este curso está cerrada. RR. HH. la puede reabrir."))

    @api.ondelete(at_uninstall=False)
    def _unlink_if_open(self):
        """@throws UserError Si la evaluación está cerrada."""
        self._check_open()

    def _notify_evaluator(self):
        """Deja una actividad a quien mide, si tiene usuario interno. Reemplaza el aviso anterior."""
        for line in self.sudo():
            line.activity_ids.unlink()
            user = line.evaluator_id.user_ids.filtered(lambda u: u.active and not u.share)[:1]
            if user and line.result == "pending":
                line.activity_schedule(
                    "mail.mail_activity_data_todo", user_id=user.id,
                    date_deadline=line.due_date or fields.Date.context_today(line),
                    summary=self.env._("Medir la eficacia de «%s»", line.schedule_id.name))
