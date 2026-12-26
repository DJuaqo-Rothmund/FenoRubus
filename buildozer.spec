[app]

# (str) Title of your application
title = AeonCrop

# (str) Package name / domain  ->  org.aeoncrop.app
# (notifications.SERVICE_CLASS depende de este nombre: org.aeoncrop.app.ServiceReminder)
package.name = app
package.domain = org.aeoncrop

# (str) Source code where the main.py live
source.dir = .

# (list) Source files to include
source.include_exts = py,png,jpg,kv,atlas,html,json,tflite,txt,ttf

# (list) Directories / files to exclude
# tools/ (scripts de desarrollo) y assets/src (originales de los dibujos) no se usan en el teléfono.
source.exclude_dirs = tests, bin, lab, .buildozer, .git, __pycache__, .pytest_cache, web, tools, assets/src
source.exclude_patterns = assets/splash_lottie.json, assets/logo_source.png, README.md, IDEAS.md

# (str) Application versioning
version = 1.0.0

# (list) Application requirements
# - kivymd se fija en 1.2.0 (API estable usada por ui/).
# - numpy y pillow tienen receta p4a; jinja2/markupsafe/pypdf/plyer son puros Python.
# - Para usar el extractor MobileNetV3 (TFLite) agregar: tflite-runtime
#   y copiar el modelo en assets/models/ (ver tools/export_mobilenet_tflite.py).
requirements = python3,kivy==2.3.1,kivymd==1.2.0,pillow,numpy,jinja2,markupsafe,plyer,pyjnius,android,pypdf,sqlite3,openssl,certifi

# (str) Presplash / icon
presplash.filename = %(source.dir)s/assets/presplash.png
# Pantalla de carga al abrir: fija y neutra (los tres frutos y «App Fenología»), hasta
# que aparece la pantalla de cultivos. La animación de cada módulo (la de frambuesa, la
# de siempre) se ve al elegir el cultivo (ver tools/make_crop_assets.py y splash_native.py).
icon.filename = %(source.dir)s/assets/icon.png
# Ícono adaptativo (Android 8+: fondo que llena la forma del ícono y logo encima). CI lo
# activa si release.env trae ICON_FG e ICON_BG (AeonCrop).
#icon.adaptive_foreground.filename = %(source.dir)s/assets/icon_fg.png
#icon.adaptive_background.filename = %(source.dir)s/assets/icon_bg.png
android.presplash_color = #F2F4EE

# (list) Supported orientations
orientation = portrait

# (list) Services: servicio en primer plano de corta duración que publica el
# recordatorio semanal cuando lo dispara AlarmManager (funciona con la app cerrada).
services = Reminder:service/reminder_service.py:foreground:foregroundServiceType=shortService

fullscreen = 0

#
# Android specific
#

# (list) Permissions
# - CAMERA: captura directa.
# - RECORD_AUDIO: dictar datos a las planillas de mediciones (se pide al usarlo).
# - READ_EXTERNAL_STORAGE / WRITE_EXTERNAL_STORAGE (<= Android 9-12) y
#   READ_MEDIA_IMAGES (Android 13+): galería y guardado local.
# - POST_NOTIFICATIONS, WAKE_LOCK, SCHEDULE_EXACT_ALARM: alarmas semanales precisas.
# - USE_EXACT_ALARM (Android 13+): concede alarmas exactas sin ajuste manual.
#   ¡Quitarla si la app se publicará en Google Play (política restringida a apps de alarma/calendario)!
# - FOREGROUND_SERVICE: servicio de recordatorio.
# - FOREGROUND_SERVICE_DATA_SYNC: seguir sincronizando con la app minimizada (SyncService.java).
# - INTERNET / ACCESS_NETWORK_STATE: respaldo de fotos en Google Drive (solo Wi-Fi opcional).
# - ACCESS_FINE/COARSE_LOCATION: ubicación GPS opcional de cada muestra (se pide al usarla).
# - ACCESS_MEDIA_LOCATION: leer las coordenadas GPS guardadas en las fotos de la galería.
# - BLUETOOTH (≤ Android 11) y BLUETOOTH_SCAN / BLUETOOTH_CONNECT (Android 12+): botones del
#   estabilizador Aochuan en la cámara de la app (AeonGimbal.java); se piden al tocar su ícono.
#   BLUETOOTH_SCAN va en android/extra_manifest.xml con «neverForLocation» (buscar sin ubicación).
android.permissions = INTERNET,
    ACCESS_FINE_LOCATION,
    ACCESS_COARSE_LOCATION,
    ACCESS_MEDIA_LOCATION,
    ACCESS_NETWORK_STATE,
    CAMERA,
    RECORD_AUDIO,
    (name=android.permission.READ_EXTERNAL_STORAGE;maxSdkVersion=32),
    (name=android.permission.WRITE_EXTERNAL_STORAGE;maxSdkVersion=28),
    READ_MEDIA_IMAGES,
    POST_NOTIFICATIONS,
    WAKE_LOCK,
    SCHEDULE_EXACT_ALARM,
    USE_EXACT_ALARM,
    FOREGROUND_SERVICE,
    FOREGROUND_SERVICE_DATA_SYNC,
    VIBRATE,
    (name=android.permission.BLUETOOTH;maxSdkVersion=30),
    (name=android.permission.BLUETOOTH_ADMIN;maxSdkVersion=30),
    BLUETOOTH_CONNECT

# (int) Target Android API / minimum API
android.api = 34
android.minapi = 26

# (bool) Accept SDK license automatically (necesario en Colab / CI)
android.accept_sdk_license = True

# (list) The Android archs to build for
# Solo arm64-v8a (teléfonos de 64 bits, prácticamente todos desde 2017).
# Compilar dos arquitecturas en una misma pasada rompe el entorno virtual de pip
# de python-for-android (reutiliza «venv» y mezcla dos versiones de pip).
# Para teléfonos antiguos de 32 bits, compilar aparte con: android.archs = armeabi-v7a
android.archs = arm64-v8a

# (str) XML extra dentro de <manifest>: <queries> para ver WhatsApp y apps de correo
# (visibilidad de paquetes de Android 11+) al enviar informes.
android.extra_manifest_xml = ./android/extra_manifest.xml

# (list) Recursos Android propios y tema de la app: en Android 12+ el splash del sistema
# (ícono en grande) queda invisible y con el color del presplash: una sola pantalla de inicio.
android.add_resources = android/res

# (list) Código Java propio: cuadro de texto nativo (teclado del teléfono con dictado y
# autocorrector), armado en Java para no depender de llamadas sueltas desde Python.
android.add_src = android/src
android.apptheme = @style/PhenoTheme

# (list) Dependencias Gradle: Google Identity Services (autorización de Google Drive).
android.gradle_dependencies = com.microsoft.onnxruntime:onnxruntime-android:1.20.0, com.google.android.gms:play-services-auth:21.2.0, androidx.camera:camera-core:1.3.4, androidx.camera:camera-camera2:1.3.4, androidx.camera:camera-lifecycle:1.3.4, androidx.camera:camera-view:1.3.4, androidx.activity:activity:1.8.2, org.jetbrains.kotlin:kotlin-stdlib-jdk7:1.8.22, org.jetbrains.kotlin:kotlin-stdlib-jdk8:1.8.22

# ONNX Runtime (Aeon IA, la IA interna: android/src/…/AeonDetector.java) trae sus librerías
# para todas las arquitecturas: solo se deja la de 64 bits (la de la app), así el APK no crece de más.
# (Sin comillas: buildozer las copia tal cual al build.gradle y ahí no harían nada.)
android.add_packaging_options = exclude 'lib/x86/libonnxruntime*.so', exclude 'lib/x86_64/libonnxruntime*.so', exclude 'lib/armeabi-v7a/libonnxruntime*.so'

# (list) Actividades propias: la cámara de la app (CameraX: zoom, enfoque, varias fotos
# seguidas y botones de un estabilizador Bluetooth). Ver android/src/…/AeonCamera.java.
android.add_activities = org.aeoncrop.AeonCamera

# (bool) Enable AndroidX support
android.enable_androidx = True

# (bool) Respaldo automático de Android DESACTIVADO: cada teléfono conserva su propia
# configuración (variedades, ajustes, registros). Con él activo, al instalar la app en
# otro teléfono con la misma cuenta de Google, Android copiaba los datos del primero.
# Los respaldos de la app (Google Drive y copia ZIP en Descargas) no se ven afectados.
android.allow_backup = False

# (str) Bootstrap
p4a.bootstrap = sdl2

# (str) Declara en el manifiesto el servicio SyncService (sincronizar minimizada).
p4a.hook = tools/p4a_hook.py

# (str) The format used to package the app for debug/release mode
android.debug_artifact = apk
android.release_artifact = aab

[buildozer]

# (int) Log level (0 = error only, 1 = info, 2 = debug (with command output))
log_level = 2

# (int) Display warning if buildozer is run as root (0 = False, 1 = True)
# En Google Colab se ejecuta como root: se desactiva la advertencia interactiva.
warn_on_root = 0
