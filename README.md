# Gestión de Personas Crucianelli: Capacitaciones (Odoo 19)

Fase 4 del reemplazo de la app de Gestión de Personas. Se apoya en el módulo de cursos de la comunidad
([`hr_course`](https://github.com/OCA/hr/tree/19.0/hr_course), de OCA) y en `hr_crucianelli`, y agrega lo que
pide el punto 7.2 de ISO 9001: definir la competencia, capacitar, evaluar la eficacia y guardar la evidencia.

Se construye por pasos. **Hecho: paso 1, base y permisos.**

| Paso | Qué trae | Estado |
|---|---|---|
| 1 | Datos del curso, rol Coordinador de Capacitación, quién ve qué, Mi formación | Hecho |
| 2 | Programa anual F09-20: fecha programada, realización y reprogramación con motivo | Pendiente |
| 3 | Participantes: convocatoria, asistencia, calificación, horas y evidencias | Pendiente |
| 4 | Eficacia: método, responsable, fecha límite y resultado | Pendiente |
| 5 | Cursos de autogestión con el aprendizaje de Odoo (eLearning) | Pendiente |
| 6 | Matriz de aplicabilidad: qué curso aplica a qué sector | Pendiente |
| 7 | Mi equipo, indicadores y exportación del F09-20 | Pendiente |
| 8 | Unión con el módulo de ISO (`iso_sgc`), en un módulo puente | Pendiente |
| 9 | Migración del histórico de la app | Pendiente |

## Qué trae `hr_course` y qué agrega este módulo

`hr_course` trae el **curso** (categoría, contenido, objetivo, criterio de evaluación), la **edición** (fechas,
lugar, instructores, costo y estados: borrador, esperando asistentes, en curso, en validación, completado) y
el **participante** con su resultado (aprobado, desaprobado, ausente, pendiente).

Este módulo agrega al curso:

- **Código** (`C12`): único, se guarda en mayúsculas y aparece delante del nombre. Se puede buscar por código.
- **Modalidad:** presencial, virtual sincrónica o virtual autogestionada.
- **Sectores** a los que apunta. Vacío: es para todos.
- **Duración** en horas.

## Quién ve qué

| Rol | Cursos | Ediciones y participantes |
|---|---|---|
| Usuario interno | Lee el catálogo | Sus propios cursos y resultados, en *Empleados › Cursos › Mi formación* |
| Responsable de sector (`hr_crucianelli`) | Lee el catálogo | Lee los de la gente de sus sectores autorizados, principales o adicionales |
| Empleados: Oficial (RR. HH.) | Lee | Lee todo |
| **Coordinador de Capacitación** (grupo nuevo) | Crea y edita | Crea, edita y lleva cada edición hasta completarla |
| Empleados: Administrador | Todo | Todo |

El Coordinador no es de RR. HH.: de cada persona ve nombre, legajo y puesto, no la ficha. Para que igual pueda
armar la lista de participantes, crear y modificar una edición corre con privilegios cuando lo hace él
(`models/hr_course_schedule.py`).

Las reglas viven en `security/hr_crucianelli_training_security.xml` y se suman a las de `hr_course`, que ya
limita a cada usuario interno a sus propios cursos.

## Instalación

Necesita `hr_course` (repo `OCA/hr`, rama 19.0; copiar solo la carpeta del módulo) y `hr_crucianelli` **con el
legajo en el perfil público** (su PR #9): sin eso, quien no es de RR. HH. no puede abrir una lista de empleados
y el Coordinador no puede cargar participantes desde la pantalla.

```bash
./odoo-bin -d <base> -i hr_crucianelli_training --stop-after-init
./odoo-bin -d <base_de_prueba> -i hr_crucianelli_training --test-tags /hr_crucianelli_training --stop-after-init
```

Dar a quien corresponda el grupo **Capacitaciones / Coordinador de Capacitación** en *Ajustes › Usuarios*.
