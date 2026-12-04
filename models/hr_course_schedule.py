"""@file
Edición de un curso (`hr.course.schedule`): el Coordinador de Capacitación arma la lista de participantes.

Los participantes son fichas de empleado (`hr.employee`), que sólo RR. HH. puede leer completas. El Coordinador
no es de RR. HH.: de cada persona ve nombre y puesto. Para que igual pueda elegir a quién convoca, crear y
escribir una edición corre con privilegios cuando lo hace un Coordinador. No gana acceso a nada más: ya tiene
permiso total sobre las ediciones, y la ficha del empleado sigue cerrada para él.
"""
from odoo import api, models

## Grupo que gestiona las ediciones sin ser de RR. HH.
COORDINATOR_GROUP = "hr_crucianelli_training.group_training_coordinator"


class HrCourseSchedule(models.Model):
    """Edición de un curso que un Coordinador de Capacitación puede crear y modificar."""

    _inherit = "hr.course.schedule"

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
        """
        return super(HrCourseSchedule, self._with_coordinator_rights()).create(vals_list).with_env(self.env)

    def write(self, vals):
        """Escribe; un Coordinador puede cambiar los participantes.

        @param vals Valores a escribir.
        @return True.
        """
        return super(HrCourseSchedule, self._with_coordinator_rights()).write(vals)

    def _waiting2inprogress_values(self):
        """Arma los participantes de la edición al iniciarla; recorre las fichas de los convocados.

        @return Valores para pasar la edición a "en curso" con sus participantes.
        """
        return super(HrCourseSchedule, self._with_coordinator_rights())._waiting2inprogress_values()
