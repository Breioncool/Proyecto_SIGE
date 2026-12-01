# SIGE — Sistema Integrado de Gestión Eclesiástica

Aplicación web modular desarrollada en **Python** y **Django 5.2** para centralizar la administración institucional, el padrón de miembros, la tesorería operativa y el control de eventos y asistencia de una organización eclesiástica con múltiples sedes (**filiales**).

---

## 1. Objetivos del sistema

- **Centralizar la información institucional:** administrar filiales, operadores, miembros, movimientos de caja y eventos en una única base de datos relacional.
- **Asegurar trazabilidad e integridad histórica:** impedir eliminaciones físicas de registros críticos (miembros, recibos, egresos y eventos), operando mediante cambios de estado auditables y motivos obligatorios de anulación o cancelación.
- **Garantizar control de acceso por funciones:** separar responsabilidades operativas y de supervisión según cuatro roles institucionales.
- **Agilizar la acreditación y comunicación:** identificar miembros mediante credenciales con código QR (`UUID`) y despachar recordatorios de eventos por correo electrónico vía SMTP.

---

## 2. Funcionalidades principales

- **Núcleo y Administración (`apps.core`):** autenticación por sesión, gestión de perfil y contraseña propia, tablero general adaptado al rol y administración de filiales y usuarios.
- **Miembros y Credenciales QR (`apps.miembros`):** empadronamiento con DNI único, estados (`ACTIVO`, `INACTIVO`, `FALLECIDO` con bloqueo de edición RN-004), pertenencia a Comisión Directiva, emisión de credenciales imprimibles con QR, verificador QR (cámara, imagen o `UUID`) y reportes censales.
- **Tesorería (`apps.tesoreria`):** cálculo de saldo operativo en tiempo real por filial, emisión de recibos de ingreso con numeración correlativa irrepetible, registro de egresos, anulaciones justificadas e informes contables imprimibles.
- **Eventos y Asistencia (`apps.eventos`):** programación de eventos (`PROGRAMADO`, `REALIZADO`, `CANCELADO` con bloqueo posterior en solo lectura), acreditación manual con buscador dinámico o por QR diferenciando miembros locales, de otras filiales y visitantes, cálculo porcentual sobre el padrón activo local, acción *Finalizar asistencia*, historial e informes imprimibles, y envío de recordatorios SMTP en texto/HTML.

*(El detalle operativo de pantallas y botones se desarrolla en [`MANUAL_USUARIO.md`](./MANUAL_USUARIO.md)).*

---

## 3. Roles y permisos

El acceso se valida en servidor (`apps/core/permissions.py`) mediante decoradores por rol y el middleware `AdminRoleRestrictionMiddleware` (respuesta HTTP `403` ante accesos no autorizados).

| Módulo / Alcance | `ADMINISTRADOR` | `SECRETARIO` | `TESORERO` | `PASTOR` |
| :--- | :---: | :---: | :---: | :---: |
| **Dashboard Global y Mi Perfil** | Sí | Sí | Sí | Sí |
| **Administración y `/admin/`** | Lectura y escritura | Sin acceso | Sin acceso | Sin acceso |
| **Miembros (Padrón, QR y Reportes)** | Lectura y escritura* | Lectura y escritura | Sin acceso | Solo lectura |
| **Eventos, Asistencia y Recordatorios** | Lectura y escritura | Lectura y escritura | Sin acceso | Solo lectura |
| **Tesorería (Ingresos, Egresos, Reportes)** | Lectura y escritura | Sin acceso | Lectura y escritura | Solo lectura |

*\*Único rol habilitado para revertir el estado `FALLECIDO` de un miembro (RN-004).*

---

## 4. Tecnologías, arquitectura y seguridad

### Stack tecnológico
- **Backend y Base de Datos:** Python `3.10+` (verificado en `3.10.11`), Django `5.2.17`, SQLite 3 (`db.sqlite3`).
- **Códigos QR e Imágenes:** `qrcode==8.2`, `pillow==12.3.0` y `pyzbar==0.1.9` (servidor); `html5-qrcode` vía CDN (cámara en navegador).
- **Interfaz:** Django Templates con hojas de impresión `@media print`, Tailwind CSS (CDN), tipografía Inter y Lucide Icons.

### Arquitectura y modelo de datos
Diseño **monolítico modular MVT** con capa de servicios de dominio (`services.py` en `miembros`, `tesoreria` y `eventos`). La base de datos SQLite normaliza diez tablas de dominio en español protegidas con `on_delete=models.PROTECT` y restricciones de unicidad: `roles`, `filiales`, `usuarios`, `miembros`, `recibos_ingreso`, `egresos`, `eventos`, `asistencias`, `recordatorios_evento` y `envios_recordatorio`.

### Método de hash y seguridad de contraseñas
El sistema nunca almacena contraseñas en texto plano. Utiliza el motor criptográfico nativo de Django 5.2 (**`PBKDF2PasswordHasher`**):
- **Algoritmo:** `PBKDF2` con `HMAC-SHA256` (`pbkdf2_sha256`).
- **Factor de trabajo:** `1.000.000` de iteraciones con una **sal aleatoria única (*salt*)** generada criptográficamente por cada contraseña.
- **Formato persistido** (columna `contrasena` en tabla `usuarios`): `pbkdf2_sha256$1000000$<salt>$<hash_base64>`.
- **Validadores activos:** similitud con datos del usuario, longitud mínima, claves comunes y claves exclusivamente numéricas (`AUTH_PASSWORD_VALIDATORS`), manteniendo la sesión activa tras cambios de clave mediante `update_session_auth_hash`.

---

## 5. Requisitos previos

- **Python `3.10` o superior** con `pip` y `venv` (Windows, Linux o macOS).
- **Librería nativa `zbar`** para lectura de imágenes QR con `pyzbar`: incluida en Windows (requiere *Visual C++ Redistributable 2013 x64* si no está instalado); en Linux instalar `libzbar0` (`apt`); en macOS instalar `zbar` (`brew`).
- **Navegador moderno con acceso a internet** para cargar recursos CDN visuales y el lector de cámara QR.
- **Cuenta SMTP** (opcional; requerida únicamente para el despacho real de correos de recordatorio).

---

## 6. Instalación y configuración

```powershell
# 1. Crear y activar entorno virtual (Windows PowerShell)
python -m venv venv
.\venv\Scripts\Activate.ps1
# En Linux/macOS: python3 -m venv venv && source venv/bin/activate

# 2. Instalar dependencias
pip install -r requirements.txt
```

Para habilitar el envío de correos SMTP, cree un archivo `.env` en la raíz (cargado automáticamente por `config/settings.py`):

```env
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_USE_SSL=False
EMAIL_HOST_USER=correo_institucional@ejemplo.org
EMAIL_HOST_PASSWORD=clave_de_aplicacion_smtp
DEFAULT_FROM_EMAIL=SIGE Notificaciones <correo_institucional@ejemplo.org>
EMAIL_TIMEOUT=10
TEST_EMAIL_ADDRESS=
```
*(En Gmail utilice una Contraseña de aplicación de 16 caracteres. Si define `TEST_EMAIL_ADDRESS`, todos los recordatorios se enviarán únicamente a esa dirección de prueba).*

---

## 7. Inicialización de la base de datos y ejecución

```bash
# 1. Crear tablas y aplicar migraciones
python manage.py migrate

# 2. Registrar los 4 roles institucionales obligatorios
python manage.py cargar_roles
```

En una base de datos nueva, cree la filial inicial y el primer usuario `ADMINISTRADOR` asignando su rol obligatorio (`Usuario.rol`):

```bash
python manage.py shell -c "from apps.core.models import Rol, Filial, Usuario; rol = Rol.objects.get(nombre='ADMINISTRADOR'); filial, _ = Filial.objects.get_or_create(nombre='Filial Central', defaults={'direccion': 'Sede Principal', 'activa': True}); u = Usuario(username='<USUARIO_ADMIN>', rol=rol, filial=filial, is_staff=True, is_superuser=True); u.set_password('<CLAVE_SEGURA>'); u.save(); print('Administrador inicial creado correctamente.')"
```

### Comandos de inicio y operación

- **Iniciar servidor web:** `python manage.py runserver` → acceder en `http://127.0.0.1:8000/` (panel técnico en `/admin/` solo para `ADMINISTRADOR`).
- **Procesar recordatorios vencidos por consola:** `python manage.py enviar_recordatorios` (agregue `--reintentar-errores` para reintentar envíos fallidos sin duplicar correos ya entregados).
- **Ejecutar pruebas automatizadas (47 tests):** `python manage.py test`

---

## 8. Estructura del repositorio

```text
proyecto-sige-main/
├── apps/
│   ├── core/          # Usuarios, Roles, Filiales, permisos RBAC y comando cargar_roles
│   ├── miembros/      # Padrón, credenciales QR (UUID), verificador y reportes censales
│   ├── tesoreria/     # Ingresos correlativos, egresos, anulaciones, saldo y balances
│   └── eventos/       # Eventos, asistencia (manual/QR/visitantes), reportes y SMTP
├── config/            # Configuración general (settings.py, urls.py, wsgi.py, asgi.py)
├── templates/         # Layout principal (base.html) y vista de permiso denegado (403.html)
├── manage.py          # CLI de administración de Django
├── requirements.txt   # Dependencias del entorno Python
├── MANUAL_USUARIO.md  # Guía práctica para usuarios finales
└── README.md          # Presentación técnica y académica del proyecto
```

---

## 9. Manual de Usuario

Las instrucciones de uso paso a paso para operadores finales se encuentran en **[`MANUAL_USUARIO.md`](./MANUAL_USUARIO.md)**.

---

## 10. Autoría

- **Proyecto:** SIGE — Sistema Integrado de Gestión Eclesiástica 
- **Autor/a:** Meza Brian
- **Carrera / Cátedra:** Analista programador, Programacion cientifica/Practica Profesional
- **Institución:** IPET 1308
