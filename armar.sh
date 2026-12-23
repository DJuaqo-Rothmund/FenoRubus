#!/usr/bin/env bash
# Arma el APK solo con las herramientas del SDK de Android (sin Gradle ni descargas).
set -euo pipefail
cd "$(dirname "$0")"
BT=$(ls -d "$ANDROID_HOME"/build-tools/[0-9]* | grep -v rc | sort -V | tail -1)
PL=$(ls -d "$ANDROID_HOME"/platforms/android-3[4-9] | sort -V | head -1)/android.jar
N=${1:-1}
O=$(mktemp -d); mkdir -p "$O/gen" "$O/cls" "$O/dex" salida
"$BT/aapt2" compile --dir res -o "$O/res.zip"
"$BT/aapt2" link -o "$O/base.apk" -I "$PL" --manifest AndroidManifest.xml -A assets --java "$O/gen" \
  --min-sdk-version 26 --target-sdk-version 34 --version-code "$N" --version-name "1.0.$N" "$O/res.zip"
javac -encoding UTF-8 -source 8 -target 8 -nowarn -classpath "$PL" -d "$O/cls" $(find src "$O/gen" -name '*.java')
"$BT/d8" --release --lib "$PL" --min-api 26 --output "$O/dex" $(find "$O/cls" -name '*.class')
(cd "$O/dex" && zip -q "$O/base.apk" classes.dex)
"$BT/zipalign" -f 4 "$O/base.apk" "$O/al.apk"
"$BT/apksigner" sign --ks debug.keystore --ks-pass pass:android --key-pass pass:android --out salida/EstudioAeonCrop.apk "$O/al.apk"
"$BT/apksigner" verify --print-certs salida/EstudioAeonCrop.apk | head -3
"$BT/aapt2" dump badging salida/EstudioAeonCrop.apk | grep -E "^package|launchable|sdkVersion|targetSdk"
ls -la salida
