"""@file
Asistente para reprogramar un curso: nueva fecha y motivo.
"""
from odoo import fields, models


class HrCourseRescheduleWizard(models.TransientModel):
    """Pide la nueva fecha y el motivo; el cambio queda en el historial del curso."""

    _name = "hr.course.reschedule.wizard"
    _description = "Reprogramar un curso"

    schedule_id = fields.Many2one("hr.course.schedule", string="Curso", required=True, readonly=True)
    current_date = fields.Date(related="schedule_id.planned_date", string="Fecha actual")
    date = fields.Date(string="Nueva fecha", required=True)
    reason = fields.Char(string="Motivo", required=True)

    def action_apply(self):
        """Guarda la reprogramación.

        @return Acción que cierra el asistente.
        """
        self.ensure_one()
        self.schedule_id._reschedule(self.date, self.reason)
        return {"type": "ir.actions.act_window_close"}
