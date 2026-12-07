# AGENTS.md — Directivas generales de desarrollo

Este archivo establece instrucciones obligatorias para cualquier agente que modifique este proyecto. Se aplica a todas las tareas, independientemente del lenguaje, framework o arquitectura.

## 1. Alcance estricto

- Implementar exclusivamente la funcionalidad solicitada y sus requisitos indispensables.
- Realizar los cambios mínimos necesarios, tanto en cantidad de archivos como en líneas y complejidad.
- No agregar funcionalidades, opciones, validaciones, controles, configuraciones, abstracciones o comportamientos que no hayan sido pedidos.
- No anticipar casos hipotéticos, necesidades futuras ni escenarios no planteados, aunque parezcan razonables o convenientes.
- No realizar mejoras accesorias, limpiezas generales ni refactorizaciones ajenas a la tarea.
- Si un aspecto indispensable es ambiguo y resolverlo implica una decisión funcional, consultar antes de implementarlo. No ampliar el alcance por iniciativa propia.

## 2. Código simple, limpio y legible

- Preferir la solución más sencilla que satisfaga íntegramente el requerimiento.
- Mantener el estilo, las convenciones y la arquitectura existentes, salvo que impidan cumplir lo solicitado.
- Reutilizar funciones, servicios y componentes existentes antes de crear otros nuevos.
- Evitar duplicar lógica: encapsular o extraer código compartido cuando exista una necesidad real y concreta de reutilización.
- No introducir capas, patrones, clases, helpers o dependencias adicionales sin una justificación directa en la funcionalidad solicitada.
- Priorizar nombres claros, flujo fácil de seguir y código mantenible. Evitar complejidad accidental.
- No modificar interfaces públicas ni comportamientos existentes salvo que sea imprescindible para la tarea.

## 3. Pruebas proporcionadas al cambio

- Crear o modificar únicamente las pruebas necesarias para verificar la funcionalidad solicitada y evitar regresiones directas del cambio.
- No agregar pruebas de escenarios hipotéticos, variantes no solicitadas o comportamientos que no forman parte del requerimiento.
- Reutilizar las estructuras y herramientas de pruebas existentes.
- No ampliar suites, fixtures, mocks o infraestructura de testing sin necesidad concreta.
- Ejecutar las pruebas pertinentes disponibles e informar el resultado; no afirmar que se ejecutaron si no fue así.

## 4. Base de datos y migraciones

- Crear migraciones únicamente cuando un cambio de esquema o de datos sea indispensable para cumplir la funcionalidad solicitada.
- Toda migración debe tener una justificación concreta y directamente vinculada con el requerimiento.
- No agregar campos, tablas, índices, restricciones, valores por defecto ni transformaciones de datos por previsión o conveniencia.
- No incluir cambios de esquema ajenos a la tarea en una misma migración.
- Respetar el mecanismo de migraciones existente y preservar los datos actuales.
- Si la funcionalidad puede resolverse correctamente sin migración, no crearla.

## 5. Política de ramas Git

- La rama productiva es `produccion`. Nunca realizar modificaciones, commits ni otras operaciones que alteren su contenido directamente en esa rama, salvo autorización explícita del operador para la tarea concreta.
- Si el operador indica una rama de trabajo, utilizar esa rama.
- Si el operador no indica ninguna rama, trabajar en `desarrollo`.
- Antes de modificar archivos, verificar la rama actual y cambiar a la rama de trabajo correspondiente.
- Si la rama requerida no está disponible o existen cambios locales que impiden cambiar de rama de forma segura, informar la situación antes de continuar. No descartar ni sobrescribir cambios existentes.
- No fusionar ni publicar cambios en `produccion` sin una instrucción explícita del operador.

## 6. Ejecución y entrega

- Antes de editar, identificar el circuito existente y el conjunto mínimo de archivos afectados.
- Limitar los cambios a ese circuito y conservar intacto todo lo demás.
- No incorporar mejoras adicionales aunque se detecten oportunidades durante la implementación.
- Al finalizar, informar brevemente qué se modificó, qué pruebas se ejecutaron y, si corresponde, por qué fue necesaria cada migración.
- Señalar por separado cualquier problema observado fuera del alcance, sin corregirlo sin autorización.

## Regla de decisión

Ante varias soluciones válidas, elegir la que cumpla exactamente lo pedido con menos cambios, menor complejidad y mayor reutilización del código existente.

**No implementar nada “por las dudas”. No convertir supuestos en requisitos. No agregar trabajo no solicitado.**


## Compatibilidad con CPlus Platform

Este proyecto se publica y despliega mediante CPlus Platform.

Toda modificación que afecte Docker, Docker Compose, dependencias, variables de entorno, settings, migraciones, tests, persistencia o mecanismos de arranque debe respetar el estándar definido en `docs/DOCKERIZACION_PLATFORM.md`.

Mantener la compatibilidad con el circuito de publicación y actualización de instalaciones existentes. No introducir cambios incompatibles sin documentarlos y consultar previamente.