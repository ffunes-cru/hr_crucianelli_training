{
    "name": "Gestión de Personas Crucianelli: Capacitaciones",
    "version": "19.0.1.0.0",
    "category": "Human Resources",
    "summary": "Cursos con código, modalidad, sectores y horas; rol Coordinador de Capacitación y acceso por sector",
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
        "views/menus.xml",
    ],
    "application": False,
    "installable": True,
}
