Animaciones de presentación de AeonCrop (Crono y Kairo), hechas cuadro a cuadro con Python
a partir de las imágenes de Flow en fuentes/ y del logo (assets/src/AeonCrop.svg).

* mitosis_v7.py  — logo -> partículas -> mezcla ciruela -> mitosis -> choque de manos (60 fps).
* espiral_v8.py  — logo con letras -> torbellino -> salen girando -> saludan, saltan, chocan
                   las manos -> vuelven en espiral -> logo (60 fps).

Uso: python espiral_v8.py <carpeta>  (espera <carpeta>/video_in con las imágenes de fuentes/
y el logo renderizado con rsvg.js) y luego ffmpeg -framerate 60 -i frames4/%04d.png video.mp4
