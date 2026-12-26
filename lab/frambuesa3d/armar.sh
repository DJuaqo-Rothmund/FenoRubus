#!/bin/sh
# Junta los modelos 3D para la app, un archivo por cultivo (el WebView de Android no carga módulos
# sueltos desde el teléfono):  sh lab/frambuesa3d/armar.sh  → assets/lab/{frambuesa,frutilla}3d.html
cd "$(dirname "$0")" && mkdir -p ../../assets/lab && T=$(mktemp -d)
npx --yes esbuild@0.25.0 main.js --bundle --minify --format=iife --charset=utf8 --log-level=warning --outfile="$T/lab3d.js"
python3 - "$T/lab3d.js" <<'P'
import re, sys
js = open(sys.argv[1], encoding="utf-8").read().replace("</script", "<\\/script")
for cultivo, titulo in (("frambuesa", "Frambuesa 3D"), ("frutilla", "Frutilla 3D")):
    h = open("index.html", encoding="utf-8").read()
    marca = '<script type="module" src="./main.js"></script>'
    assert marca in h
    h = h.replace(marca, f'<script>self.CULTIVO="{cultivo}";</script><script>' + js + "</script>")
    h = re.sub(r"<title>.*?</title>", f"<title>{titulo}</title>", h)
    h = re.sub(r'<meta name="claude:search"[^>]*>\n', "", h)
    h = re.sub(r'<link rel="stylesheet" href="https://fonts[^>]*>\n', "", h)      # sin internet: letra del teléfono
    open(f"../../assets/lab/{cultivo}3d.html", "w", encoding="utf-8").write(h)
P
rm -r "$T"; ls -la ../../assets/lab
