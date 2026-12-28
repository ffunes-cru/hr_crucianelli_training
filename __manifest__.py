{
    "name": "Gestión de Personas Crucianelli: Capacitaciones",
    "version": "19.0.1.1.0",
    "category": "Human Resources",
    "summary": "Programa anual F09-20 con aprobación de Dirección, participantes, evidencias y acceso por sector",
    "author": "Franco Funes",
    "license": "AGPL-3",
    "depends": [
        "hr_course",
        "hr_crucianelli",
    ],
    "data": [
        "security/hr_crucianelli_training_security.xml",
        "security/ir.model.access.csv",
        "views/hr_course_views.xml",
        "views/hr_course_schedule_views.xml",
        "views/hr_course_attendee_views.xml",
        "views/hr_training_program_views.xml",
        "wizards/hr_course_reschedule_wizard_views.xml",
        "views/menus.xml",
    ],
    "application": False,
    "installable": True,
}
