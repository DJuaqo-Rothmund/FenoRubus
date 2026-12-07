package org.rubus.fenorubus;

import android.app.Activity;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.util.Log;

import java.util.ArrayList;

/**
 * Dictado EN VIVO con el reconocimiento de voz del propio teléfono (el mismo del teclado):
 * el texto aparece mientras se habla, sin subir el audio a ninguna IA. Si el teléfono tiene
 * el idioma descargado (Android 12+), funciona sin internet.
 *
 * Continuo: el reconocedor de Android se detiene tras unos segundos de silencio; aquí se
 * vuelve a lanzar solo hasta que se toca «Terminar». Python lo consulta cada ~150 ms
 * (getText, getPartial, getLevel, getState, getError): nada de callbacks entre hilos.
 */
public class LiveDictation {
    private static final String TAG = "LiveDictation";
    private static SpeechRecognizer rec;
    private static Activity act;
    private static Intent intent;
    private static final Handler main = new Handler(Looper.getMainLooper());
    private static final StringBuilder text = new StringBuilder();
    private static volatile String partial = "";
    private static volatile String state = "idle";      // idle | starting | listening | paused | error
    private static volatile String error = "";
    private static volatile float level = 0f;
    private static volatile boolean active = false;
    private static volatile boolean onDevice = false;
    private static String lang = "es-CL";

    public static boolean available(Activity a) {
        return SpeechRecognizer.isRecognitionAvailable(a);
    }

    public static boolean isOnDevice() { return onDevice; }
    public static String getText() { synchronized (text) { return text.toString(); } }
    public static String getPartial() { return partial; }
    public static String getState() { return state; }
    public static String getError() { return error; }
    public static float getLevel() { return level; }

    /** Empieza (o retoma) a escuchar. language: «es-CL», «es-ES»… */
    public static void start(final Activity a, final String language, final boolean reset) {
        act = a;
        lang = language == null || language.isEmpty() ? "es-CL" : language;
        if (reset) {
            synchronized (text) { text.setLength(0); }
            partial = "";
        }
        error = "";
        active = true;
        state = "starting";
        a.runOnUiThread(new Runnable() {
            @Override public void run() { create(true); listen(); }
        });
    }

    /** Pausa: deja de escuchar sin borrar lo dictado. */
    public static void pause() {
        active = false;
        state = "paused";
        main.post(new Runnable() {
            @Override public void run() {
                try { if (rec != null) rec.stopListening(); } catch (Exception e) { Log.w(TAG, e); }
            }
        });
    }

    /** Terminar: lo último que se alcanzó a oír se suma al texto. */
    public static void stop() {
        active = false;
        state = "idle";
        String p = partial;
        if (p != null && !p.isEmpty()) {
            append(p);
            partial = "";
        }
        main.post(new Runnable() {
            @Override public void run() { destroy(); }
        });
    }

    private static void append(String s) {
        s = s.trim();
        if (s.isEmpty()) return;
        synchronized (text) {
            if (text.length() > 0) text.append(' ');
            text.append(s);
        }
    }

    private static void destroy() {
        try {
            if (rec != null) { rec.cancel(); rec.destroy(); }
        } catch (Exception e) { Log.w(TAG, e); }
        rec = null;
    }

    private static void create(boolean preferDevice) {
        destroy();
        onDevice = false;
        if (preferDevice && Build.VERSION.SDK_INT >= 31) {
            try {
                if (SpeechRecognizer.isOnDeviceRecognitionAvailable(act)) {
                    rec = SpeechRecognizer.createOnDeviceSpeechRecognizer(act);
                    onDevice = true;
                }
            } catch (Exception e) { Log.w(TAG, e); rec = null; }
        }
        if (rec == null) rec = SpeechRecognizer.createSpeechRecognizer(act);
        rec.setRecognitionListener(listener);
        intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang);
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, lang);
        intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        intent.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true);
        intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
        intent.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 6000);
        intent.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 4000);
        intent.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS, 15000);
        intent.putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, act.getPackageName());
    }

    private static void listen() {
        if (!active || rec == null) return;
        try {
            rec.startListening(intent);
        } catch (Exception e) {
            Log.w(TAG, e);
            error = String.valueOf(e.getMessage());
            state = "error";
        }
    }

    private static void again(long ms) {
        if (!active) return;
        main.postDelayed(new Runnable() {
            @Override public void run() { if (active) { try { rec.cancel(); } catch (Exception e) { } listen(); } }
        }, ms);
    }

    private static String best(Bundle b) {
        if (b == null) return "";
        ArrayList<String> r = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        return r != null && !r.isEmpty() && r.get(0) != null ? r.get(0) : "";
    }

    private static final RecognitionListener listener = new RecognitionListener() {
        @Override public void onReadyForSpeech(Bundle params) { if (active) state = "listening"; }
        @Override public void onBeginningOfSpeech() { }
        @Override public void onRmsChanged(float rmsdB) { level = Math.max(0f, Math.min(1f, (rmsdB + 2f) / 12f)); }
        @Override public void onBufferReceived(byte[] buffer) { }
        @Override public void onEndOfSpeech() { level = 0f; }

        @Override public void onError(int code) {
            level = 0f;
            if (!active) return;
            // Silencio o nada reconocido: se sigue escuchando.
            if (code == SpeechRecognizer.ERROR_NO_MATCH || code == SpeechRecognizer.ERROR_SPEECH_TIMEOUT
                    || code == SpeechRecognizer.ERROR_RECOGNIZER_BUSY || code == SpeechRecognizer.ERROR_CLIENT) {
                again(250);
                return;
            }
            // El reconocimiento del teléfono no tiene el idioma: se prueba con el de Google.
            if (onDevice && (code == 12 || code == 13 || code == SpeechRecognizer.ERROR_SERVER)) {
                create(false);
                again(200);
                return;
            }
            String[] why = {"", "sin conexión (red lenta)", "sin conexión", "problema con el audio",
                    "el servicio de voz falló", "", "", "", "ocupado", "falta el permiso del micrófono",
                    "demasiados pedidos", "el servicio de voz se desconectó", "idioma no disponible",
                    "idioma no descargado"};
            error = code >= 0 && code < why.length && !why[code].isEmpty() ? why[code] : ("error " + code);
            if (code == SpeechRecognizer.ERROR_NETWORK || code == SpeechRecognizer.ERROR_NETWORK_TIMEOUT
                    || code == SpeechRecognizer.ERROR_SERVER || code == 11) {
                again(1200);                       // se reintenta solo
                return;
            }
            state = "error";
            active = false;
        }

        @Override public void onResults(Bundle results) {
            append(best(results));
            partial = "";
            again(120);                            // sigue escuchando hasta «Terminar»
        }

        @Override public void onPartialResults(Bundle partialResults) {
            String p = best(partialResults);
            if (!p.isEmpty()) partial = p;
        }

        @Override public void onEvent(int eventType, Bundle params) { }
    };
}
