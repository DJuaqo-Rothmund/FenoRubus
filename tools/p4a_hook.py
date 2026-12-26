"""
tools/p4a_hook.py
=================
Gancho de python-for-android (buildozer.spec: p4a.hook): declara en el AndroidManifest el
servicio SyncService (sincronizar con la app minimizada). Buildozer solo sabe declarar
servicios de Python, que corren en otro proceso; este va en el de la app y Android 14 exige
su tipo (dataSync).
"""
import os

MANIFEST = os.path.join("src", "main", "AndroidManifest.xml")
SERVICE = ('        <service android:name="org.aeoncrop.SyncService"\n'
           '                 android:exported="false"\n'
           '                 android:foregroundServiceType="dataSync" />\n')


def add_service(xml: str) -> str:
    if "org.aeoncrop.SyncService" in xml:
        return xml
    head, sep, tail = xml.rpartition("</application>")
    if not sep:
        raise RuntimeError("AndroidManifest.xml sin </application>: no se pudo declarar SyncService")
    return head.rstrip(" ") + SERVICE + "    " + sep + tail


def before_apk_assemble(_toolchain):
    with open(MANIFEST, encoding="utf-8") as f:
        xml = f.read()
    with open(MANIFEST, "w", encoding="utf-8") as f:
        f.write(add_service(xml))
    print("SyncService declarado en", os.path.abspath(MANIFEST))
