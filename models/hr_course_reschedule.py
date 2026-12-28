"""@file
Reprogramaciones de un curso (`hr.course.reschedule`): de qué fecha a cuál, por qué, quién y cuándo.
"""
from odoo import fields, models


class HrCourseReschedule(models.Model):
    """Un cambio de la fecha programada. Lo crea solo el asistente de reprogramación y no se edita."""

    _name = "hr.course.reschedule"
    _description = "Reprogramación de un curso"
    _order = "id desc"
    _rec_name = "date_to"

    schedule_id = fields.Many2one(
        "hr.course.schedule", string="Curso", required=True, ondelete="cascade", index=True)
    date_from = fields.Date(string="Fecha anterior", required=True)
    date_to = fields.Date(string="Nueva fecha", required=True)
    reason = fields.Char(string="Motivo", required=True)
    user_id = fields.Many2one("res.users", string="Quién la cambió", required=True)
