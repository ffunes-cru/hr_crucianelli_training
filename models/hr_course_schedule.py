"""@file
Edición de un curso (`hr.course.schedule`): es el renglón del programa anual F09-20.

- **Aprobación:** Dirección aprueba el programa o el curso agregado; sin eso el curso no empieza.
- **Fechas:** la programada, sus reprogramaciones con motivo y la de realización.
- **Participantes:** quedan convocados desde que la edición espera asistentes.

Los participantes son fichas de empleado (`hr.employee`), que sólo RR. HH. puede leer completas. El Coordinador
no es de RR. HH.: de cada persona ve nombre y puesto. Para que igual pueda elegir a quién convoca, crear y
escribir una edición corre con privilegios cuando lo hace un Coordinador. No gana acceso a nada más: ya tiene
permiso total sobre las ediciones, y la ficha del empleado sigue cerrada para él.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import html2plaintext

## Grupo que gestiona las ediciones sin ser de RR. HH.
COORDINATOR_GROUP = "hr_crucianelli_training.group_training_coordinator"
## Estados a los que solo llega una edición aprobada.
STARTED_STATES = ("in_progress", "in_validation", "completed")


class HrCourseSchedule(models.Model):
    """Curso programado, con su aprobación, sus fechas y sus participantes."""

    _inherit = "hr.course.schedule"
    _order = "planned_date, id"

    name = fields.Char(compute="_compute_name", store=True, readonly=False, precompute=True)
    authorized_by = fields.Many2one(required=False)
    cost = fields.Monetary(required=False)
    program_id = fields.Many2one(
        "hr.training.program", string="Programa anual", compute="_compute_program_id", store=True, readonly=False,
        index=True, ondelete="restrict", tracking=True)
    planned_date = fields.Date(string="Fecha programada", tracking=True)
    start_date = fields.Date(string="Fecha de realización")
    reschedule_ids = fields.One2many(
        "hr.course.reschedule", "schedule_id", string="Reprogramaciones", readonly=True)
    original_date = fields.Date(string="Fecha original", compute="_compute_reschedule", compute_sudo=True)
    reschedule_reason = fields.Char(
        string="Motivo de la reprogramación", compute="_compute_reschedule", compute_sudo=True)
    approved_by = fields.Many2one("res.users", string="Aprobado por", readonly=True, copy=False)
    approved_on = fields.Datetime(string="Aprobado el", readonly=True, copy=False, tracking=True)
    evidence_ids = fields.Many2many(
        "ir.attachment", "hr_course_schedule_evidence_rel", "schedule_id", "attachment_id", string="Evidencias",
        help="Planilla de asistencia, material u otra constancia de todo el curso.")

    course_code = fields.Char(related="course_id.code", string="Código")
    course_objective = fields.Text(string="Objetivo", compute="_compute_course_objective")
    course_department_ids = fields.Many2many(related="course_id.department_ids", string="Sectores")
    course_duration = fields.Float(related="course_id.duration_hours", string="Duración (horas)")
    attended_count = fields.Integer(string="Asistieron", compute="_compute_attended_count")

    @api.depends("course_id")
    def _compute_name(self):
        """Propone el nombre del curso."""
        for schedule in self:
            schedule.name = schedule.name or schedule.course_id.name

    @api.depends("course_id.objective")
    def _compute_course_objective(self):
        """Objetivo sin formato, para que en la planilla exportada se lea."""
        for schedule in self:
            schedule.course_objective = html2plaintext(schedule.course_id.objective or "").strip()

    @api.depends("planned_date")
    def _compute_program_id(self):
        """Propone el programa del año de la fecha. Reprogramar no saca al curso del suyo."""
        programs = {p.year: p for p in self.env["hr.training.program"].search([])}
        for schedule in self:
            year = str(schedule.planned_date.year) if schedule.planned_date else None
            schedule.program_id = schedule.program_id or programs.get(year)

    @api.depends("reschedule_ids")
    def _compute_reschedule(self):
        """Fecha que tenía antes de la primera reprogramación y motivo de la última."""
        for schedule in self:
            history = schedule.reschedule_ids.sorted("id")
            schedule.original_date = history[:1].date_from
            schedule.reschedule_reason = history[-1:].reason

    @api.depends("course_attendee_ids.attended")
    def _compute_attended_count(self):
        """Cuántas personas asistieron."""
        for schedule in self:
            schedule.attended_count = len(schedule.course_attendee_ids.filtered("attended"))

    # ------------------------------------------------------------------
    # Guardar
    # ------------------------------------------------------------------
    def _with_coordinator_rights(self):
        """El mismo conjunto con privilegios si el usuario es Coordinador de Capacitación.

        @return hr.course.schedule (en modo superusuario para un Coordinador; igual para el resto).
        """
        if not self.env.su and self.env.user.has_group(COORDINATOR_GROUP):
            return self.sudo()
        return self

    @api.model_create_multi
    def create(self, vals_list):
        """Crea ediciones; un Coordinador puede cargarles participantes.

        @param vals_list Lista de diccionarios de valores.
        @return Las ediciones creadas, en el entorno de quien llamó.
        @throws AccessError Si se intenta crearlas aprobadas o empezadas.
        """
        if not self.env.su:
            for vals in vals_list:
                if vals.get("approved_on") or vals.get("approved_by") or vals.get("state") in STARTED_STATES:
                    raise AccessError(self.env._("Un curso nuevo empieza en borrador y sin aprobar."))
        schedules = super(HrCourseSchedule, self._with_coordinator_rights()).create(vals_list).with_env(self.env)
        schedules.evidence_ids._link_training_evidence(schedules)
        return schedules

    def write(self, vals):
        """Escribe; un Coordinador puede cambiar los participantes.

        @param vals Valores a escribir.
        @return True.
        @throws AccessError Si se toca la aprobación sin los botones.
        @throws UserError Si se empieza un curso sin aprobar, o se cambia el curso o la fecha ya aprobados.
        """
        if not self.env.su and {"approved_on", "approved_by"} & set(vals):
            raise AccessError(self.env._("La aprobación del curso la registra Dirección con su botón."))
        self._check_approved_changes(vals)
        result = super(HrCourseSchedule, self._with_coordinator_rights()).write(vals)
        if "evidence_ids" in vals:
            self.evidence_ids._link_training_evidence(self)
        if "attendant_ids" in vals or vals.get("state") == "waiting_attendees":
            self.filtered(lambda s: s.state == "waiting_attendees")._sync_attendees()
        return result

    def _check_approved_changes(self, vals):
        """Cuida que lo que se dicta sea lo que Dirección aprobó.

        @param vals Valores que se van a escribir.
        @throws UserError Curso sin aprobar que empieza, o curso o fecha aprobados que cambian.
        """
        for schedule in self:
            if not schedule.approved_on:
                if vals.get("state") in STARTED_STATES and schedule.state not in STARTED_STATES:
                    raise UserError(self.env._(
                        "«%s» no puede empezar: falta la aprobación de Dirección.", schedule.name))
                continue
            if "course_id" in vals and vals["course_id"] != schedule.course_id.id:
                raise UserError(self.env._("«%s» ya está aprobado: no se puede cambiar de curso.", schedule.name))
            if ("planned_date" in vals and schedule.planned_date and not self.env.context.get("training_reschedule")
                    and fields.Date.to_date(vals["planned_date"]) != schedule.planned_date):
                raise UserError(self.env._(
                    "«%s» ya está aprobado: para cambiar la fecha usá Reprogramar y poné el motivo.", schedule.name))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_approved(self):
        """@throws UserError Si el curso ya fue aprobado: se cancela, no se borra."""
        if any(schedule.approved_on for schedule in self):
            raise UserError(self.env._("Un curso aprobado no se borra: cancelalo."))

    # ------------------------------------------------------------------
    # Aprobación y fechas
    # ------------------------------------------------------------------
    def _set_approved(self, user):
        """Deja constancia de la aprobación. Quien llama ya controló el permiso.

        @param user Usuario de Dirección que aprueba.
        """
        for schedule in self.sudo():
            schedule.write({
                "approved_by": user.id, "approved_on": fields.Datetime.now(),
                "authorized_by": schedule.authorized_by.id or user.employee_id.id})

    def action_approve(self):
        """Dirección aprueba cursos sueltos: los que se agregan durante el año.

        @throws AccessError Si el usuario no es de Dirección.
        """
        self.env["hr.training.program"]._check_approver()
        self.filtered(lambda s: not s.approved_on and s.state != "cancelled")._set_approved(self.env.user)

    def _reschedule(self, date, reason):
        """Cambia la fecha programada y guarda el motivo.

        @param date Nueva fecha.
        @param reason Motivo.
        @throws UserError Si el curso ya empezó, no tenía fecha o la fecha es la misma.
        """
        self.ensure_one()
        self.check_access("write")
        if self.state not in ("draft", "waiting_attendees"):
            raise UserError(self.env._("Solo se reprograma un curso que todavía no empezó."))
        if not self.planned_date or self.planned_date == date:
            raise UserError(self.env._("Poné una fecha distinta de la programada."))
        self.env["hr.course.reschedule"].sudo().create({
            "schedule_id": self.id, "date_from": self.planned_date, "date_to": date, "reason": reason,
            "user_id": self.env.uid})
        self.with_context(training_reschedule=True).planned_date = date

    def action_reschedule(self):
        """@return Acción que abre el asistente para reprogramar."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window", "name": self.env._("Reprogramar"), "target": "new",
            "res_model": "hr.course.reschedule.wizard", "view_mode": "form",
            "context": {"default_schedule_id": self.id},
        }

    # ------------------------------------------------------------------
    # Participantes
    # ------------------------------------------------------------------
    def _sync_attendees(self):
        """Deja un participante por persona convocada, para que pueda contestar antes de que el curso empiece."""
        for schedule in self._with_coordinator_rights():
            attendees = schedule.with_context(active_test=False).course_attendee_ids
            attendees.filtered(lambda a: a.active and a.employee_id not in schedule.attendant_ids).active = False
            attendees.filtered(lambda a: not a.active and a.employee_id in schedule.attendant_ids).active = True
            schedule.course_attendee_ids = [
                (0, 0, schedule._attendee_values(employee))
                for employee in schedule.attendant_ids - attendees.employee_id]

    def _waiting2inprogress_values(self):
        """Empieza el curso: arma los participantes y propone la fecha de realización.

        @return Valores para pasar la edición a "en curso" con sus participantes.
        """
        values = super(HrCourseSchedule, self._with_coordinator_rights())._waiting2inprogress_values()
        if not self.start_date:
            values["start_date"] = fields.Date.context_today(self)
        return values

    def all_passed(self):
        """Aprueba a quienes están pendientes. A los ausentes y desaprobados no los toca."""
        for schedule in self:
            schedule.course_attendee_ids.filtered(lambda a: a.result == "pending").result = "passed"
