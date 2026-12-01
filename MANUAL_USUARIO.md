# Manual de Usuario — Sistema SIGE

Guía práctica del **Sistema Integrado de Gestión Eclesiástica (SIGE)** para usuarios finales.

---

## Índice

1. [Introducción](#1-introducción)
2. [Acceso e interfaz principal](#2-acceso-e-interfaz-principal)
3. [Roles de usuario](#3-roles-de-usuario)
4. [Módulos del sistema](#4-módulos-del-sistema)
5. [Procedimientos paso a paso](#5-procedimientos-paso-a-paso)
6. [Reportes y consultas](#6-reportes-y-consultas)
7. [Mensajes y errores frecuentes](#7-mensajes-y-errores-frecuentes)
8. [Recomendaciones de uso](#8-recomendaciones-de-uso)

---

## 1. Introducción

**SIGE** es un sistema web diseñado para centralizar la administración de la iglesia y sus sedes (**filiales**). Permite empadronar miembros y emitir sus credenciales con código QR, registrar ingresos y gastos de tesorería con saldo en tiempo real, programar eventos con control de asistencia (manual o por QR), enviar recordatorios por correo electrónico e imprimir informes oficiales.

---

## 2. Acceso e interfaz principal

1. Abra el navegador e ingrese a la dirección del sistema (por ejemplo, `http://127.0.0.1:8000/`).
2. Complete **Usuario** y **Contraseña** y pulse **Ingresar al sistema**.

### Organización de la pantalla
- **Menú lateral izquierdo:** muestra su rol activo arriba, los módulos permitidos para su cuenta (**Dashboard**, **Miembros**, **Eventos**, **Tesorería**, **Administración**), el acceso a **Mi Perfil** y abajo el botón **Cerrar sesión**.
- **Barra superior oscura:** indica la pantalla actual, la filial en consulta y los botones de acción rápida.
- **Área central:** presenta tarjetas de resumen, buscadores, formularios y tablas.
- **Notificaciones flotantes (abajo a la derecha):** confirman cada operación sin desplazar la pantalla; se cierran solas o pulsando **`×`**.

---

## 3. Roles de usuario

| Rol | Menús habilitados | Operaciones permitidas | Restricciones |
| :--- | :--- | :--- | :--- |
| **ADMINISTRADOR** | Todos los menús | Control total de filiales, usuarios, miembros, tesorería, eventos, asistencia y reversión del estado `Fallecido`. | Sin restricciones. |
| **SECRETARIO** | `Dashboard`, `Miembros`, `Eventos`, `Mi Perfil` | Alta y edición de miembros, credenciales y verificador QR, gestión de eventos, asistencia, recordatorios y reportes del área. | Sin acceso a **Tesorería** ni **Administración**. No edita fichas en estado `Fallecido`. |
| **TESORERO** | `Dashboard`, `Tesorería`, `Mi Perfil` | Emisión e impresión de recibos de ingreso, registro de egresos, anulaciones justificadas y reportes financieros. | Sin acceso a **Miembros**, **Eventos** ni **Administración**. |
| **PASTOR** | `Dashboard`, `Miembros`, `Eventos`, `Tesorería`, `Mi Perfil` | Supervisión de **solo lectura**: consulta tableros, padrones, credenciales, asistencias, recibos y reportes imprimibles. | No puede crear, editar, cancelar ni anular registros, ni entrar a **Administración**. |

Si intenta ingresar a una pantalla ajena a su rol, verá el aviso **Sección no autorizada para tu rol** con el botón **Volver al Dashboard**.

---

## 4. Módulos del sistema

- **Dashboard:** resumen inicial de membresía y saldo de caja de la filial, últimos movimientos y accesos rápidos según el rol.
- **Administración *(solo Administrador)*:** organizado en **Filiales y Anexos** (**Nueva Filial**, **Editar**) y **Usuarios y Permisos** (**Nuevo Usuario**, **Editar**).
- **Miembros:** padrón general con indicadores (*Activos*, *Comisión Directiva*, *Inactivos*, *Fallecidos*), filtros de búsqueda y botones **Nuevo Miembro**, **Credencial**, **Editar**, **Verificar QR** y **Reportes y Censo**.
- **Tesorería:** selector de **Filial en Consulta**, indicadores (*Saldo Operativo Actual*, *Ingresos Válidos*, *Egresos Registrados*, *Movimientos Anulados*), tablas de movimientos y botones **Emitir Recibo**, **Registrar Egreso** y **Reportes Financieros**.
- **Eventos:** agenda filtrable con pestañas (**Todos los Eventos**, **Próximos Programados**, **Eventos Anteriores**), estados (`PROGRAMADO`, `REALIZADO`, `CANCELADO`), acreditación en tres categorías (*Miembros de la filial*, *Miembros de otras filiales* y *Visitantes no registrados*), **Recordatorios**, **Historial de Asistencia** y **Reportes**.
- **Mi Perfil:** actualización de datos propios (**Guardar datos**) y cambio de clave (**Actualizar contraseña**) manteniendo la sesión abierta.

---

## 5. Procedimientos paso a paso

### 5.1. Crear nuevos registros

- **Filial o Usuario *(Administrador)*:** en **Administración**, pulse **Nueva Filial** (complete nombre, contacto y marque *Filial activa y operativa*) o **Nuevo Usuario** (defina usuario, rol, filial, contraseña y marque *Usuario activo*) y guarde.
- **Miembro *(Administrador / Secretario)*:** en **Miembros → Nuevo Miembro**, complete **Nombres**, **Apellidos**, **DNI** y **Filial** (más contacto opcional y casilla *Pertenece a la comisión directiva* si es activo). Pulse **Guardar** o **Guardar e imprimir** para abrir directamente su credencial QR.
- **Recibo de Ingreso *(Administrador / Tesorero)*:** en **Tesorería → Emitir Recibo**, indique **Filial**, **Fecha de emisión**, **Miembro** (déjelo vacío si es un aporte anónimo), **Concepto** (*Diezmo*, *Ofrenda*, *Donación*, *Otro*) y **Monto**. Pulse **Emitir Recibo** (asigna número correlativo automático) y luego **Imprimir Recibo**.
- **Egreso *(Administrador / Tesorero)*:** en **Tesorería → Registrar Egreso**, seleccione **Filial**, **Fecha del gasto**, **Categoría** (*Servicios*, *Mantenimiento*, *Ayuda Social*, *Administración*, *Otro*), **Monto**, **Descripción** y **N° Comprobante** opcional; pulse **Registrar Egreso**.
- **Evento *(Administrador / Secretario)*:** en **Eventos → Nuevo Evento**, cargue **Nombre del evento**, **Descripción** opcional, **Fecha y hora de inicio** (y fin opcional no anterior al inicio), **Filial asociada**, **Responsable** y estado `Programado`; pulse **Guardar Evento**.

### 5.2. Consultar, editar y gestionar credenciales QR

- **Búsqueda y edición:** utilice los cuadros de búsqueda y selectores de cada listado y pulse **Filtrar** (**Limpiar** para restablecer). Para modificar un registro existente pulse **Editar** en su fila (**Guardar cambios** en Miembros; **Guardar Evento** en eventos `PROGRAMADO`). En edición de usuarios, dejar la contraseña vacía conserva la actual.
- **Emitir y verificar Credencial QR:** en **Miembros**, pulse **Credencial** sobre un miembro para **Imprimir Credencial** o **Descargar QR**. Para validar cualquier carnet vaya a **Miembros → Verificar QR** y use **1. Iniciar Cámara QR**, **2. Analizar Imagen QR** (archivo PNG/JPG) o **3. Verificar Código** (`UUID`); el panel derecho informará si es **CREDENCIAL VÁLIDA** (`ACTIVO`) o **CREDENCIAL INHABILITADA**.

### 5.3. Bajas, anulaciones y cancelaciones (sin borrado físico)

SIGE protege el historial institucional y **no elimina registros físicamente**:
- **Miembros:** edite la ficha y cambie **Estado** a `Inactivo` o `Fallecido` (una ficha `Fallecido` queda bloqueada y solo un **Administrador** puede revertirla).
- **Filiales y Usuarios:** edite el registro en **Administración** y destilde la casilla de activo.
- **Ingresos y Egresos:** en **Tesorería**, pulse el ícono **`⊗`** del movimiento vigente, escriba el **Motivo de anulación** obligatorio y pulse **Confirmar Anulación**. El registro pasa a `ANULADO`, deja de afectar el saldo y conserva visibles su fecha y motivo sin reutilizar su número de recibo.
- **Eventos:** en el detalle de un evento `PROGRAMADO`, pulse **Cancelar**, indique el **Motivo de cancelación** y presione **Confirmar Cancelación** (suspende también sus recordatorios pendientes).

### 5.4. Control de asistencia, cierre de eventos y recordatorios

Con el evento en estado `PROGRAMADO` (*Administrador / Secretario*):
1. **Asistencia por QR:** ingrese a **Asistencia QR** (o botón **QR** del listado) y acredite mediante **Iniciar Cámara QR**, **Procesar Imagen y Registrar Presente** o lector USB / código en **Registrar Presente**. Marca `PRESENTE` sin duplicar lecturas repetidas y distingue miembros locales y de otras filiales.
2. **Asistencia Manual y Visitantes:** ingrese a **Asistencia Manual** (o **Lista**):
   - Use **Buscar y Registrar Miembro** para localizar por nombre, apellido o DNI a miembros de la filial o de **otras filiales**, elegir su estado (`Presente`, `Tarde`, `Justificado`, `Ausente`) y pulsar **Registrar**.
   - Use **Registrar Visitante no Empadronado** cargando nombre, apellido, estado y observación opcional, y pulse **Agregar Visitante**.
   - En las tres tablas inferiores (*Miembros de la filial*, *Miembros de otras filiales*, *Visitantes no registrados*) puede ajustar estados u observaciones, usar **Marcar todos Presente** y pulsar **Guardar Cambios**.
3. **Finalizar asistencia y cerrar evento:** pulse **Finalizar asistencia** para convertir automáticamente en `Ausente` a los miembros activos **Pendientes** de la filial organizadora (sin afectar a otras filiales ni visitantes). Una vez revisado todo el evento, pulse **Marcar Realizado**; el evento quedará archivado en **solo lectura**.
4. **Recordatorios por correo:** en el detalle del evento pulse **Recordatorios**, elija el **Tipo de recordatorio** (*Convocatoria*, *48 horas antes*, *24 horas antes* o *Día del evento*), fecha sugerida y mensaje opcional. Tilde **Procesar y enviar inmediatamente al guardar** o use luego **Enviar ahora** / **Reintentar pendientes** en la tabla (omite miembros sin correo y evita reenvíos duplicados).

---

## 6. Reportes y consultas

En los tres módulos operativos, seleccione los filtros en la barra superior, pulse **Generar** / **Generar Reporte** y haga clic en **Imprimir Informe Oficial** para imprimir en papel o guardar en PDF:

- **Miembros (`Reportes y Censo`):** ofrece *Padrón con Filtros*, *Solo Comisión Directiva* (únicamente directivos activos) y *Censo por Filiales* (comparativa por sede y porcentaje sobre el padrón general).
- **Tesorería (`Reportes Financieros`):** permite filtrar por filial y fechas para emitir *Balance General* (ingresos, egresos, saldo del período y desglose porcentual), *Solo Ingresos / Aportes*, *Solo Gastos / Egresos*, *Mayores Aportantes* y *Movimientos Anulados* (con fecha y motivo de anulación, excluidos del saldo).
- **Eventos (`Historial de Asistencia` y `Reportes`):** permite consultar asistencias generales o por miembro (**Imprimir Historial**) y emitir *Resumen por Eventos*, *Nómina de un Evento* o *Consolidado por Miembro*.
  - **Cálculo del % de Asistencia:** se calcula exclusivamente sobre el total de **miembros activos de la filial organizadora**, tomando **Presente + Tarde** como asistencia efectiva. **Justificados**, **Pendientes**, **Miembros de otras filiales** y **Visitantes** se informan por separado sin alterar dicho porcentaje.

---

## 7. Mensajes y errores frecuentes

| Mensaje o situación | Causa y solución |
| :--- | :--- |
| **"Tus credenciales no son correctas."** | Usuario/clave erróneos o cuenta inactiva. Verifique los datos o solicite reactivación/nueva clave al **Administrador**. |
| **"Sección no autorizada para tu rol"** | Su perfil no tiene permisos para esa vista. Pulse **Volver al Dashboard**. |
| **DNI duplicado al registrar miembro** | El DNI ya figura en el padrón. Búsquelo en **Miembros** para consultar o reactivar su ficha existente. |
| **"Solo un miembro ACTIVO puede pertenecer a la Comisión Directiva."** | Cambie el estado del miembro a `Activo` o destilde la casilla de comisión directiva. |
| **Ficha bloqueada en miembro `FALLECIDO`** | Protección histórica activa. Solo un **Administrador** puede revertir ese estado si fue un error. |
| **"El evento está REALIZADO / CANCELADO y ya no admite modificaciones..."** | Los eventos cerrados son de solo lectura. Complete la asistencia antes de pulsar **Marcar Realizado**. |
| **"ASISTENCIA YA REGISTRADA PREVIAMENTE"** | La credencial QR ya fue acreditada en ese evento; el sistema evita duplicarla automáticamente. |
| **"CREDENCIAL INHABILITADA"** / **Error de cámara QR** | Si está inhabilitada, revise el estado del miembro (`Inactivo`/`Fallecido`). Si falla la cámara, habilite permisos del navegador o suba la imagen del QR. |
| **Servidor SMTP "Pendiente de configurar"** | Solicite al encargado técnico completar las credenciales de correo en el archivo `.env` del servidor. |

---

## 8. Recomendaciones de uso

- **Controle importes y destinatarios antes de confirmar** recibos o egresos, ya que los comprobantes anulados quedan registrados permanentemente para auditoría.
- **Cargue el correo electrónico de cada miembro** en su ficha para asegurar la recepción de recordatorios de eventos.
- **Respete la secuencia de cierre en eventos:** registrar asistencias → revisar tardanzas/justificados → pulsar **Finalizar asistencia** → pulsar **Marcar Realizado**.
- **Al imprimir credenciales, recibos o reportes**, utilice márgenes *Mínimos* o *Predeterminados* en el navegador (el menú y controles se ocultan automáticamente).
- **Cierre siempre su sesión** desde el botón **Cerrar sesión** al retirarse del equipo.
