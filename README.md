# Estudio AeonCrop

App para teléfono y tablet que acomoda, pieza por pieza, las pantallas de AeonCrop. Funciona sin internet.

- `assets/index.html`: el editor. `assets/s/`: las pantallas, sacadas de la app en cada diseño y color.
- `src/`: la app de Android (una ventana web y los archivos para exportar y traer cambios).
- `./armar.sh`: arma `salida/EstudioAeonCrop.apk` con el SDK de Android.

**Exportar** crea `estudio-aeoncrop-FECHA.json`: `cambios` por `diseño.pantalla` (`n` piezas, `col` colores por
estilo, `add` piezas nuevas, `note`) y `resumen` para leer. Los cambios se pasan a la app en la rama `claude/lab-1.2`.
