package cl.aeoncrop.estudio;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.MediaStore;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Collections;

import org.json.JSONObject;

/** El editor de diseños de AeonCrop (assets/index.html) como app: sin internet, con archivos. */
public class Estudio extends Activity {
    private static final String SITIO = "estudio.local";   // dirección interna: no sale a la red
    private static final int GUARDAR = 1, ABRIR = 2;
    private WebView web;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);                      // ahí quedan los cambios
        s.setSupportZoom(false);
        s.setTextZoom(100);                                // la letra del diseño no sigue la del equipo
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setOverScrollMode(WebView.OVER_SCROLL_NEVER);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return SITIO.equals(r.getUrl().getHost()) ? archivo(r.getUrl().getPath()) : null;
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                return !SITIO.equals(r.getUrl().getHost());
            }
        });
        web.addJavascriptInterface(new Puente(), "EstudioApp");
        setContentView(web);
        web.loadUrl("https://" + SITIO + "/index.html");
    }

    private WebResourceResponse archivo(String ruta) {
        String p = ruta == null || ruta.length() < 2 ? "index.html" : ruta.substring(1);
        String tipo = p.endsWith(".html") ? "text/html" : p.endsWith(".css") ? "text/css"
                : p.endsWith(".json") ? "application/json" : p.endsWith(".ttf") ? "font/ttf" : "text/plain";
        try {
            return new WebResourceResponse(tipo, tipo.startsWith("font") ? null : "utf-8", getAssets().open(p));
        } catch (IOException e) {
            return new WebResourceResponse("text/plain", "utf-8", 404, "No existe", Collections.<String, String>emptyMap(),
                    new ByteArrayInputStream(new byte[0]));
        }
    }

    /** Lo que la página puede pedirle a Android. */
    private class Puente {
        /** Elegir dónde guardar: Google Drive, Descargas… */
        @JavascriptInterface
        public void save(final String nombre, final String texto) {
            runOnUiThread(() -> {
                if (!dejar(texto)) return;
                Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("application/json").putExtra(Intent.EXTRA_TITLE, nombre);
                lanzar(i, GUARDAR);
            });
        }

        /** Enviar por WhatsApp, correo, Drive… (deja una copia en Descargas). */
        @JavascriptInterface
        public void share(final String nombre, final String texto) {
            if (Build.VERSION.SDK_INT < 29) {
                save(nombre, texto);
                return;
            }
            runOnUiThread(() -> {
                try {
                    ContentValues v = new ContentValues();
                    v.put(MediaStore.MediaColumns.DISPLAY_NAME, nombre);
                    v.put(MediaStore.MediaColumns.MIME_TYPE, "application/json");
                    Uri u = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                    escribir(u, texto.getBytes(StandardCharsets.UTF_8));
                    Intent i = new Intent(Intent.ACTION_SEND).setType("application/json").putExtra(Intent.EXTRA_STREAM, u)
                            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    i.setClipData(android.content.ClipData.newRawUri(nombre, u));
                    startActivity(Intent.createChooser(i, "Enviar cambios"));
                } catch (Exception e) {
                    decir("No se pudo preparar el archivo");
                }
            });
        }

        @JavascriptInterface
        public void open() {
            runOnUiThread(() -> lanzar(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("*/*"), ABRIR));
        }
    }

    private void lanzar(Intent i, int cual) {
        try {
            startActivityForResult(i, cual);
        } catch (ActivityNotFoundException e) {
            decir("Este equipo no tiene un selector de archivos");
        }
    }

    /** El texto espera en un archivo: Android puede cerrar la app mientras se elige el lugar. */
    private File espera() {
        return new File(getCacheDir(), "exportar.json");
    }

    private boolean dejar(String texto) {
        try (OutputStream o = new FileOutputStream(espera())) {
            o.write(texto.getBytes(StandardCharsets.UTF_8));
            return true;
        } catch (IOException e) {
            decir("No hay espacio para preparar el archivo");
            return false;
        }
    }

    private static byte[] leer(InputStream in) throws IOException {
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        byte[] b = new byte[16384];
        for (int n; (n = in.read(b)) > 0; ) o.write(b, 0, n);
        return o.toByteArray();
    }

    private void escribir(Uri u, byte[] datos) throws IOException {
        try (OutputStream o = getContentResolver().openOutputStream(u, "w")) {
            if (o == null) throw new IOException("sin salida");
            o.write(datos);
        }
    }

    @Override
    protected void onActivityResult(final int cual, int res, final Intent data) {
        super.onActivityResult(cual, res, data);
        if (res != RESULT_OK || data == null || data.getData() == null) return;
        final Uri u = data.getData();
        new Thread(() -> {                                 // Drive puede tardar
            try {
                if (cual == GUARDAR) {
                    try (InputStream in = new FileInputStream(espera())) {
                        escribir(u, leer(in));
                    }
                    decir("Archivo guardado");
                } else if (cual == ABRIR) {
                    try (InputStream in = getContentResolver().openInputStream(u)) {
                        llamar("estudioFile", new String(leer(in), StandardCharsets.UTF_8));
                    }
                }
            } catch (Exception e) {
                decir(cual == GUARDAR ? "No se pudo guardar el archivo" : "No se pudo abrir el archivo");
            }
        }).start();
    }

    private void decir(String t) {
        llamar("estudioMsg", t);
    }

    private void llamar(final String fn, final String arg) {
        runOnUiThread(() -> web.evaluateJavascript("window." + fn + "&&" + fn + "(" + JSONObject.quote(arg) + ")", null));
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("!!(window.estudioBack&&estudioBack())", r -> {
            if (!"true".equals(r)) moveTaskToBack(true);
        });
    }
}
