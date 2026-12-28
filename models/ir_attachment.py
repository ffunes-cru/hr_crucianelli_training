"""@file
Evidencias de capacitación: el archivo toma los permisos del registro al que se adjunta.
"""
from odoo import models


class IrAttachment(models.Model):
    """Archivo adjunto que se puede usar como evidencia de un curso."""

    _inherit = "ir.attachment"

    def _link_training_evidence(self, records):
        """Ata a su registro los archivos recién subidos.

        El campo de archivos los sube sueltos, y un archivo suelto solo lo ve quien lo subió. Se atan únicamente
        los que subió el mismo usuario: así nadie llega a un archivo ajeno poniéndolo como evidencia.

        @param records Participantes o cursos que tienen estos archivos en `evidence_ids`.
        """
        for record in records:
            record.evidence_ids.sudo().filtered(
                lambda a: not a.res_id and a.create_uid.id == self.env.uid
            ).write({"res_model": record._name, "res_id": record.id})
