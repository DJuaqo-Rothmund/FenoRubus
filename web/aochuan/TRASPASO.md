# Traspaso: app propia para el estabilizador Aochuan Smart XE

Pega este texto al empezar la nueva conversación (en el repositorio correcto) y adjunta o indica dónde están `PROTOCOLO.md` e `index.html`.

## Objetivo
Replicar la app oficial (ACPLAY, `com.aochuan.acplay`) para usar todos los botones del Smart XE: zoom, rueda de enfoque y disparo de foto/video, sin depender del modo genérico de "bajar volumen", que pierde el zoom y otras funciones.

## Qué ya está hecho
1. Se descompiló la app ACPLAY 1.6.6 (xapk en Google Drive, carpeta "Aochuan Smart XE - App") con jadx.
2. Se documentó el protocolo Bluetooth LE completo en `PROTOCOLO.md`:
   - Dos familias de firmware: "Wenbang" (servicio FFE0, escribir FFE1, notificar FFE2) y "Yangguo" (FFD0, escribir FFD1, notificar FFD2).
   - Formatos de trama, checksums, eventos de botón (0x84) y de rueda (0x86), y comandos (estado, recentrar, orientación, modos).
   - El Smart XE es el modelo interno 64 y la app lo reconoce por el nombre Bluetooth ("Smart X…").
3. Se escribió un prototipo web, `index.html` (Web Bluetooth + cámara, solo Chrome en Android):
   - Conecta, detecta la familia y se suscribe a las notificaciones.
   - Rueda → zoom o enfoque manual; botón → foto o iniciar/detener video; doble clic → cambiar de cámara; botón de recentrar.
   - Modo Diagnóstico que muestra los bytes recibidos.
   - Respaldo: la tecla de volumen también dispara.

## Dónde vive ahora
- Repositorio FenoRubus, carpeta `web/aochuan/` (index.html, PROTOCOLO.md y este archivo).
- Se publica en HTTPS junto con la web de PhenoRubus (GitHub Pages / Netlify), en la ruta `/aochuan/`.
- Cambios del 30-11-2026: la rueda mantenida hace zoom/enfoque continuo hasta que llega el «parar» (o 4 s sin eventos);
  el sondeo de estado ya no se duplica al reconectar; las notificaciones se leen respetando el desplazamiento del buffer.
  Las tramas generadas se comprobaron contra los ejemplos de PROTOCOLO.md.

## Ajustes del Smart XE en la cámara (GimbalSettings.java)
- Se abren tocando el ícono de Bluetooth (conectado) o manteniéndolo presionado.
- Botones: cada acción (foto, cambiar cámara, Listo, cambiar función de la rueda, recentrar, flash, cuadrícula)
  se asigna tocándola y pulsando el botón en el mango; mantener presionada la quita. «Restablecer» vuelve a los
  de la app oficial. AeonGimbal solo informa «id:estado» (o «fXXXX» en Yangguo) y la cámara busca la acción.
- Rueda de enfoque: Enfoque / Exposición / Zoom, con sensibilidad 1–10.

## Pendiente
- Probar la página publicada con el estabilizador real.
- Con el modo Diagnóstico, confirmar qué id/estado manda cada botón físico del XE y ajustar el mapeo en `handleWB`/`handleYG`.
- Más adelante: app Android nativa (Kotlin + CameraX/Camera2) para tener enfoque manual real, video 4K, guardado en la galería y seguimiento.
