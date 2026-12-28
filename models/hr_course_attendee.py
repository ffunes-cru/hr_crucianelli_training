"""@file
Participante de un curso (`hr.course.attendee`) con los datos del F09-20: convocatoria, asistencia, calificación,
horas y evidencias.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class HrCourseAttendee(models.Model):
    """Participante: la persona contesta la convocatoria y RR. HH. registra lo demás."""

    _inherit = "hr.course.attendee"

    ## Resultado del curso: con el curso completado no cambia, porque es la evidencia del F09-20.
    _RESULT_FIELDS = {"result", "attended", "score", "hours", "employee_id", "course_schedule_id", "active"}

    course_id = fields.Many2one(related="course_schedule_id.course_id", string="Curso", store=True, index=True)
    legajo = fields.Integer(related="employee_id.legajo", string="Legajo")
    department_id = fields.Many2one(related="employee_id.department_id", string="Sector")
    confirmation = fields.Selection(
        [("pending", "Sin respuesta"), ("confirmed", "Confirmó"), ("declined", "No va a asistir")],
        string="Convocatoria", default="pending", required=True)
    confirmation_date = fields.Datetime(string="Respondió el", readonly=True, copy=False)
    confirmed_by = fields.Many2one("res.users", string="Respuesta cargada por", readonly=True, copy=False)
    attended = fields.Boolean(
        string="Asistió", compute="_compute_attended", store=True, readonly=False, precompute=True)
    score = fields.Float(string="Calificación", digits=(5, 2), help="De 0 a 100. Vacía si no hubo examen.")
    hours = fields.Float(
        string="Horas", compute="_compute_hours", store=True, readonly=False, precompute=True,
        help="Horas de la persona. Se proponen las del curso cuando asistió.")
    evidence_ids = fields.Many2many(
        "ir.attachment", "hr_course_attendee_evidence_rel", "attendee_id", "attachment_id", string="Evidencias",
        help="Examen, certificado u otra constancia de esta persona.")
    evidence_count = fields.Integer(string="Archivos", compute="_compute_evidence_count")
    can_answer = fields.Boolean(compute="_compute_can_answer")

    _score_range = models.Constraint("CHECK(score >= 0 AND score <= 100)", "La calificación va de 0 a 100.")
    _hours_positive = models.Constraint("CHECK(hours >= 0)", "Las horas no pueden ser negativas.")

    @api.depends("result")
    def _compute_attended(self):
        """Aprobar o desaprobar implica haber asistido; ausente, no. Con el resultado pendiente queda lo cargado."""
        for attendee in self:
            if attendee.result in ("passed", "failed"):
                attendee.attended = True
            elif attendee.result == "absent":
                attendee.attended = False
            else:
                attendee.attended = attendee.attended

    @api.depends("attended")
    def _compute_hours(self):
        """Propone la duración del curso a quien asistió, y ninguna hora a quien no."""
        for attendee in self:
            if not attendee.attended:
                attendee.hours = 0
            else:
                attendee.hours = attendee.hours or attendee.course_schedule_id.course_id.duration_hours

    @api.depends("evidence_ids")
    def _compute_evidence_count(self):
        """Cantidad de archivos, para la lista."""
        for attendee in self:
            attendee.evidence_count = len(attendee.evidence_ids)

    @api.depends("employee_id", "state")
    @api.depends_context("uid")
    def _compute_can_answer(self):
        """La persona contesta su propia convocatoria, hasta que el curso empieza."""
        for attendee in self:
            attendee.can_answer = (
                attendee.state == "waiting_attendees" and attendee.employee_id in self.env.user.employee_ids)

    @api.constrains("result", "attended")
    def _check_attended(self):
        """@throws ValidationError Si el resultado y la asistencia se contradicen."""
        for attendee in self:
            if (attendee.result in ("passed", "failed")) != attendee.attended and attendee.result != "pending":
                raise ValidationError(self.env._("El resultado no coincide con la asistencia."))

    @api.model_create_multi
    def create(self, vals_list):
        """@param vals_list Lista de diccionarios de valores.
        @return Los participantes creados, con sus evidencias enlazadas.
        """
        attendees = super().create(vals_list)
        attendees.evidence_ids._link_training_evidence(attendees)
        return attendees

    def write(self, vals):
        """Registra quién contestó la convocatoria y cuida el resultado de un curso completado.

        @param vals Valores a escribir.
        @return True.
        @throws UserError Si el curso está completado.
        """
        if self._RESULT_FIELDS & set(vals) and any(a.state == "completed" for a in self):
            raise UserError(self.env._(
                "El curso está completado. Para corregir un resultado, volvelo antes a borrador."))
        if "confirmation" in vals:
            answered = vals["confirmation"] != "pending"
            vals = dict(vals, confirmation_date=answered and fields.Datetime.now(),
                        confirmed_by=answered and self.env.uid)
        result = super().write(vals)
        if "evidence_ids" in vals:
            self.evidence_ids._link_training_evidence(self)
        return result

    def _answer(self, answer):
        """Guarda la respuesta de la persona. Con privilegios, porque sobre su registro solo tiene lectura.

        @param answer "confirmed" o "declined".
        @throws AccessError Si la convocatoria no es de quien contesta.
        @throws UserError Si el curso ya empezó.
        """
        for attendee in self:
            if attendee.employee_id not in self.env.user.employee_ids:
                raise AccessError(self.env._("Cada persona contesta su propia convocatoria."))
            if not attendee.can_answer:
                raise UserError(self.env._("La convocatoria de este curso ya cerró."))
        self.sudo().write({"confirmation": answer})

    def action_confirm(self):
        """La persona confirma que va."""
        self._answer("confirmed")

    def action_decline(self):
        """La persona avisa que no va."""
        self._answer("declined")
