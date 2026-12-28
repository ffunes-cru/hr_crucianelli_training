# Gestión de Personas Crucianelli: Capacitaciones (Odoo 19)

Fase 4 del reemplazo de la app de Gestión de Personas. Se apoya en el módulo de cursos de la comunidad
([`hr_course`](https://github.com/OCA/hr/tree/19.0/hr_course), de OCA) y en `hr_crucianelli`, y agrega lo que
pide el punto 7.2 de ISO 9001: definir la competencia, capacitar, evaluar la eficacia y guardar la evidencia.

Se construye por pasos. **Hechos: pasos 1 a 4.**

| Paso | Qué trae | Estado |
|---|---|---|
| 1 | Datos del curso, rol Coordinador de Capacitación, quién ve qué, Mi formación | Hecho |
| 2 | Programa anual F09-20: fecha programada, realización y reprogramación con motivo, aprobación de Dirección | Hecho |
| 3 | Participantes: convocatoria, asistencia, calificación, horas y evidencias | Hecho |
| 4 | Eficacia: método, quién mide, fecha prevista, resultado y cierre de RR. HH. | Hecho |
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

## Programa anual (F09-20)

En *Empleados › Cursos › Programa anual (F09-20)* hay un programa por año, para todas las empresas. Cada renglón es
un curso programado (la edición de `hr_course`).

1. El Coordinador crea el programa del año, carga los cursos con su fecha programada y aprieta **Pedir aprobación**.
   A cada persona de Dirección le queda una actividad.
2. Dirección aprieta **Aprobar programa** y quedan aprobados todos sus cursos.
3. Un curso que se agrega durante el año entra solo al programa de su fecha, **sin aprobar**. Dirección lo aprueba
   desde *Cursos por aprobar* o desde el programa.

**Un curso sin aprobar no puede empezar.** Queda registrado quién aprobó y cuándo, y eso no se puede escribir por fuera
de los botones.

- **Fechas:** programada y de realización. Una vez aprobado, la programada se cambia con **Reprogramar**, que pide el
  motivo. Se guardan todas las reprogramaciones y el curso sigue en el programa original.
- **Convocatoria:** al pasar a *Esperando asistentes*, cada convocado aparece en la lista. La persona contesta «Voy a
  ir» o «No puedo ir» en *Mi formación*; por quien no tiene usuario lo carga el Coordinador.
- **Resultados:** asistencia, resultado, calificación (0 a 100), horas (se proponen las del curso) y evidencias por
  persona. Las evidencias de todo el curso, como la planilla de asistencia, van en la solapa *Evidencias*.
- Con el curso **completado** los resultados no se cambian: para corregir hay que volverlo a borrador.
- **Auditoría:** el botón *Cursos* del programa abre el F09-20 en lista y *Participantes* las personas. Las dos se
  exportan a Excel desde el engranaje; el usuario necesita el permiso de Odoo para exportar datos.

## Eficacia

En el curso se eligen los métodos: **examen**, **en el puesto**, **indicadores**, varios a la vez o ninguno (no
aplica), y a los cuántos días se mide. Al completar una edición se arma una medición por método:

| Método | Quién mide (se propone) |
|---|---|
| Examen | El instructor, si hay uno solo. El porcentaje sale de los participantes: aprobados sobre los que rindieron |
| En el puesto, indicadores | El responsable del sector de quienes asistieron, si uno solo los abarca a todos |

Si no hay uno solo que corresponda, queda vacío y lo eligen RR. HH. o el Coordinador en la solapa *Eficacia*, donde
también se pueden sumar mediciones. A quien mide y tiene usuario le queda una actividad; el responsable las ve además en
*Cursos › Eficacia por medir*. Por un instructor externo carga el resultado RR. HH.

El resultado del curso es el de sus mediciones si coinciden, y *parcialmente eficaz* si no. Cuando están todas, **RR. HH.**
aprieta **Cerrar eficacia**: queda quién cerró y cuándo, y nada cambia hasta que RR. HH. la reabra.

## Quién ve qué

| Rol | Cursos | Ediciones y participantes |
|---|---|---|
| Usuario interno | Lee el catálogo | Sus propios cursos y resultados, en *Empleados › Cursos › Mi formación* |
| Responsable de sector (`hr_crucianelli`) | Lee el catálogo | Lee los de la gente de sus sectores autorizados, principales o adicionales, y mide su eficacia |
| Quien dicta o mide un curso | Lee el catálogo | Lee ese curso (el instructor, también sus participantes) y carga su medición |
| Empleados: Oficial (RR. HH.) | Lee | Lee todo; carga mediciones y cierra la eficacia |
| **Coordinador de Capacitación** (grupo nuevo) | Crea y edita | Crea, edita y lleva cada edición hasta completarla |
| **Aprobación (Dirección)** (grupo nuevo) | Lee el catálogo | Lee todas las ediciones y las aprueba; no ve los resultados de cada persona |
| Empleados: Administrador | Todo | Todo, menos aprobar |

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

Dar a quien corresponda los grupos **Capacitaciones / Coordinador de Capacitación** y **Programa anual de
capacitación / Aprobación (Dirección)** en *Ajustes › Usuarios*.
