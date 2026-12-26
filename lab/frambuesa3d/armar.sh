#!/bin/sh
# Junta el simulador en un solo archivo para la app (el WebView de Android no carga módulos
# sueltos desde el teléfono):  sh lab/frambuesa3d/armar.sh  → assets/lab/frambuesa3d.html
cd "$(dirname "$0")" && mkdir -p ../../assets/lab
npx --yes esbuild@0.25.0 main.js --bundle --minify --format=iife --charset=utf8 --outfile=/tmp/lab3d.js
python3 - <<'P'
import re
h = open("index.html", encoding="utf-8").read()
js = open("/tmp/lab3d.js", encoding="utf-8").read().replace("</script", "<\\/script")
h = h.replace('<script type="module" src="./main.js"></script>', "<script>" + js + "</script>")
h = re.sub(r'<link rel="stylesheet" href="https://fonts[^>]*>\n', "", h)      # sin internet: letra del teléfono
open("../../assets/lab/frambuesa3d.html", "w", encoding="utf-8").write(h)
P
ls -la ../../assets/lab
