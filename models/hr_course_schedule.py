"""@file
Edición de un curso (`hr.course.schedule`): es el renglón del programa anual F09-20.

- **Aprobación:** Dirección aprueba el programa o el curso agregado; sin eso el curso no empieza.
- **Fechas:** la programada, sus reprogramaciones con motivo y la de realización.
- **Participantes:** quedan convocados desde que la edición espera asistentes.
- **Eficacia:** al completarla se arman las mediciones del curso; RR. HH. cierra cuando están todas.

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

    ## Constancias de quién y cuándo: solo las escriben los botones.
    _CONSTANCY_FIELDS = {"approved_on", "approved_by", "effectiveness_closed_on", "effectiveness_closed_by"}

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

    effectiveness_ids = fields.One2many(
        "hr.course.effectiveness", "schedule_id", string="Mediciones de eficacia")
    effectiveness_result = fields.Selection(
        [("not_applicable", "No aplica"), ("pending", "Pendiente"), ("effective", "Eficaz"),
         ("partial", "Parcialmente eficaz"), ("not_effective", "No eficaz")],
        string="Eficacia", compute="_compute_effectiveness_result", store=True)
    effectiveness_method = fields.Char(related="course_id.effectiveness_method", string="Método de medición")
    effectiveness_evaluators = fields.Char(
        string="Quién mide", compute="_compute_effectiveness_detail", compute_sudo=True)
    effectiveness_pct = fields.Float(
        string="% de aprobación del examen", compute="_compute_effectiveness_detail", compute_sudo=True)
    effectiveness_closed_by = fields.Many2one("res.users", string="Eficacia cerrada por", readonly=True, copy=False)
    effectiveness_closed_on = fields.Datetime(string="Eficacia cerrada el", readonly=True, copy=False, tracking=True)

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

    @api.depends("effectiveness_ids.result", "state", "course_id.effectiveness_exam",
                 "course_id.effectiveness_on_the_job", "course_id.effectiveness_indicators")
    def _compute_effectiveness_result(self):
        """Resultado del curso: el de sus mediciones si coinciden, y parcialmente eficaz si no."""
        for schedule in self:
            results = set(schedule.effectiveness_ids.mapped("result"))
            if not results:
                measured = schedule.course_id and schedule.course_id._effectiveness_kinds()
                # Una edición completada sin mediciones es de antes de este módulo, o no se mide
                schedule.effectiveness_result = (
                    "pending" if measured and schedule.state != "completed" else "not_applicable")
            elif "pending" in results:
                schedule.effectiveness_result = "pending"
            else:
                schedule.effectiveness_result = results.pop() if len(results) == 1 else "partial"

    @api.depends("effectiveness_ids.evaluator_id", "effectiveness_ids.approval_pct", "effectiveness_ids.kind")
    def _compute_effectiveness_detail(self):
        """Datos de las mediciones para el F09-20."""
        for schedule in self:
            lines = schedule.effectiveness_ids
            schedule.effectiveness_evaluators = ", ".join(lines.evaluator_id.mapped("name"))
            schedule.effectiveness_pct = lines.filtered(lambda line: line.kind == "exam")[:1].approval_pct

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
                if (vals.get("state") in STARTED_STATES
                        or any(vals.get(name) for name in self._CONSTANCY_FIELDS)):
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
        if not self.env.su and self._CONSTANCY_FIELDS & set(vals):
            raise AccessError(self.env._("La aprobación y el cierre se registran con sus botones."))
        if "state" in vals and any(s.effectiveness_closed_on and s.state != vals["state"] for s in self):
            raise UserError(self.env._("La eficacia de este curso está cerrada: RR. HH. la tiene que reabrir antes."))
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

    # ------------------------------------------------------------------
    # Eficacia
    # ------------------------------------------------------------------
    def validation2complete(self):
        """Completa el curso y arma las mediciones de eficacia que le tocan."""
        result = super().validation2complete()
        self._prepare_effectiveness()
        return result

    def _prepare_effectiveness(self):
        """Crea una medición por cada método del curso que todavía no la tenga. Si el curso se volvió a completar, las
        que ya están quedan como estaban."""
        for schedule in self.sudo():
            missing = [kind for kind in schedule.course_id._effectiveness_kinds()
                       if kind not in schedule.effectiveness_ids.mapped("kind")]
            end = schedule.end_date or schedule.start_date or fields.Date.context_today(schedule)
            self.env["hr.course.effectiveness"].sudo().create([{
                "schedule_id": schedule.id,
                "kind": kind,
                "evaluator_id": schedule._default_evaluator(kind).id,
                "due_date": fields.Date.add(end, days=schedule.course_id.effectiveness_days),
                "approval_pct": schedule._exam_approval_pct() if kind == "exam" else 0,
            } for kind in missing])

    def _default_evaluator(self, kind):
        """Quién mide: el instructor el examen; lo demás, el responsable de los sectores de quienes asistieron.

        @param kind Método de medición.
        @return res.partner, vacío si no hay uno solo que corresponda: lo elige RR. HH.
        """
        self.ensure_one()
        if kind == "exam":
            return self.instructor_ids if len(self.instructor_ids) == 1 else self.env["res.partner"]
        departments = self.course_attendee_ids.filtered("attended").employee_id.department_id
        managers = self.env.ref("hr_crucianelli.group_sector_manager").all_user_ids.filtered(
            lambda user: user.active and user.hr_sector_ids and departments
            and departments <= self.env["hr.department"].search([("id", "child_of", user.hr_sector_ids.ids)]))
        return managers.partner_id if len(managers) == 1 else self.env["res.partner"]

    def _exam_approval_pct(self):
        """@return Porcentaje de aprobados entre quienes tienen resultado, sin los ausentes."""
        self.ensure_one()
        graded = self.course_attendee_ids.filtered(lambda a: a.result in ("passed", "failed"))
        passed = graded.filtered(lambda a: a.result == "passed")
        return round(100 * len(passed) / len(graded), 2) if graded else 0

    @api.model
    def _check_effectiveness_closer(self):
        """@throws AccessError Si el usuario no es de RR. HH."""
        if not (self.env.is_superuser() or self.env.user.has_group("hr.group_hr_user")):
            raise AccessError(self.env._("La evaluación de la eficacia la cierra RR. HH."))

    def action_close_effectiveness(self):
        """RR. HH. cierra la evaluación; queda quién y cuándo.

        @throws AccessError Si el usuario no es de RR. HH.
        @throws UserError Si el curso no está completado o le falta alguna medición.
        """
        self._check_effectiveness_closer()
        for schedule in self.sudo().filtered(lambda s: not s.effectiveness_closed_on):
            if schedule.state != "completed" or not schedule.effectiveness_ids:
                raise UserError(self.env._("«%s» no tiene una evaluación para cerrar.", schedule.name))
            if "pending" in schedule.effectiveness_ids.mapped("result"):
                raise UserError(self.env._("A «%s» todavía le falta un resultado.", schedule.name))
            schedule.write({
                "effectiveness_closed_by": self.env.user.id, "effectiveness_closed_on": fields.Datetime.now()})

    def action_reopen_effectiveness(self):
        """RR. HH. reabre la evaluación para corregirla. El cierre anterior queda en el historial del curso.

        @throws AccessError Si el usuario no es de RR. HH.
        """
        self._check_effectiveness_closer()
        self.sudo().write({"effectiveness_closed_by": False, "effectiveness_closed_on": False})
