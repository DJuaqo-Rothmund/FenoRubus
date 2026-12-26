package org.aeoncrop;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.util.Log;

/**
 * Mantiene viva la app mientras sincroniza con Google Drive, aunque se minimice o se apague
 * la pantalla, y muestra el avance en una notificación con barra.
 *
 * Corre en el MISMO proceso de la app: el trabajo lo siguen haciendo los hilos de Python
 * (background.py); sin este servicio Android congela el proceso a los pocos segundos de
 * minimizarlo. Android 12+ demora unos 10 s en mostrar la notificación: las sincronizaciones
 * cortas no se notan.
 *
 * Los métodos estáticos se pueden llamar desde cualquier hilo: todo pasa por el principal.
 */
public class SyncService extends Service {
    private static final String TAG = "SyncService";
    private static final String CHANNEL = "aeoncrop_sync";
    private static final int ID = 7095;
    private static final int ID_DONE = 7096;
    private static final long LOCK_MS = 30 * 60 * 1000L;     // se renueva con cada avance

    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    // Solo se tocan en el hilo principal:
    private static SyncService self;          // el servicio, ya en primer plano
    private static boolean wanted;            // hay trabajo en curso
    private static boolean requested;         // pedido a Android, aún no arranca
    private static String title = "", text = "";
    private static int percent = -1;

    private PowerManager.WakeLock lock;

    /** Muestra o actualiza el avance (percent < 0: barra sin cantidad). */
    public static void show(final Context ctx, final String newTitle, final String newText, final int newPercent) {
        final Context app = ctx.getApplicationContext();
        MAIN.post(new Runnable() {
            @Override public void run() {
                wanted = true;
                title = newTitle;
                text = newText;
                percent = newPercent;
                if (self != null) {
                    self.refresh();
                } else if (!requested) {
                    request(app);
                }
            }
        });
    }

    /** Terminó el trabajo. Con texto, deja un aviso normal con el resultado. */
    public static void hide(final Context ctx, final String doneTitle, final String doneText) {
        final Context app = ctx.getApplicationContext();
        MAIN.post(new Runnable() {
            @Override public void run() {
                wanted = false;
                // Si Android aún no lo arranca, no se puede detener (la app se cerraría):
                // onStartCommand ve que ya no hace falta y se detiene ahí.
                if (self != null) self.finish();
                if (doneText != null && doneText.length() > 0) {
                    try {
                        manager(app).notify(ID_DONE, build(app, doneTitle, doneText, 0, false));
                    } catch (RuntimeException e) {
                        Log.w(TAG, "aviso final: " + e);
                    }
                }
            }
        });
    }

    /** Quita el aviso del resultado (se volvió a la app). */
    public static void clearDone(final Context ctx) {
        manager(ctx).cancel(ID_DONE);
    }

    /** Ejecuta algo en el hilo principal de Android (sigue vivo con la app minimizada). */
    public static void post(Runnable r) {
        MAIN.post(r);
    }

    private static void request(Context app) {
        try {
            Intent i = new Intent(app, SyncService.class);
            if (Build.VERSION.SDK_INT >= 26) app.startForegroundService(i);
            else app.startService(i);
            requested = true;
        } catch (RuntimeException e) {
            // Android 12+: no se puede partir con la app ya minimizada. Se intenta de nuevo
            // en el próximo avance (al volver a la app funciona).
            Log.w(TAG, "no se pudo iniciar: " + e);
        }
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        requested = false;
        self = this;
        try {
            Notification n = build(this, title, text, percent, true);
            if (Build.VERSION.SDK_INT >= 29) startForeground(ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
            else startForeground(ID, n);
            hold();
        } catch (RuntimeException e) {
            Log.w(TAG, "primer plano: " + e);
            finish();
            return START_NOT_STICKY;
        }
        if (!wanted) finish();
        return START_NOT_STICKY;
    }

    private void refresh() {
        try {
            manager(this).notify(ID, build(this, title, text, percent, true));
            hold();
        } catch (RuntimeException e) {
            Log.w(TAG, "avance: " + e);
        }
    }

    /** La CPU sigue trabajando con la pantalla apagada. */
    private void hold() {
        if (lock == null) {
            PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
            lock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "aeoncrop:sync");
            lock.setReferenceCounted(false);
        }
        lock.acquire(LOCK_MS);
    }

    private void release() {
        if (lock != null && lock.isHeld()) lock.release();
        lock = null;
    }

    private void finish() {
        if (self == this) self = null;
        release();
        stopForeground(true);
        stopSelf();
    }

    /** Android corta los servicios de datos muy largos (6 h): se termina en orden. */
    public void onTimeout(int startId, int fgsType) {
        finish();
    }

    /** Se cerró la app desde «recientes»: ya no hay quién sincronice. */
    @Override public void onTaskRemoved(Intent rootIntent) {
        wanted = false;
        finish();
        super.onTaskRemoved(rootIntent);
    }

    @Override public void onDestroy() {
        if (self == this) self = null;
        release();
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) {
        return null;
    }

    private static NotificationManager manager(Context ctx) {
        return (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
    }

    private static Notification build(Context ctx, String title, String text, int percent, boolean ongoing) {
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "Sincronización con Drive",
                    NotificationManager.IMPORTANCE_LOW);       // sin sonido ni vibración
            ch.setDescription("Avance de la sincronización mientras la app está minimizada");
            ch.setShowBadge(false);
            manager(ctx).createNotificationChannel(ch);
            b = new Notification.Builder(ctx, CHANNEL);
        } else {
            b = new Notification.Builder(ctx);
        }
        int icon = ctx.getResources().getIdentifier("ic_stat_logo", "drawable", ctx.getPackageName());
        b.setSmallIcon(icon != 0 ? icon : android.R.drawable.stat_notify_sync);
        b.setColor(0xFF0AB654);
        b.setContentTitle(title);
        b.setContentText(text);
        b.setOnlyAlertOnce(true);
        if (ongoing) {
            b.setOngoing(true);
            b.setProgress(100, Math.max(0, percent), percent < 0);
            if (percent >= 0) b.setSubText(percent + " %");
        } else {
            b.setAutoCancel(true);
            b.setStyle(new Notification.BigTextStyle().bigText(text));
        }
        Intent open = ctx.getPackageManager().getLaunchIntentForPackage(ctx.getPackageName());
        if (open != null) {
            b.setContentIntent(PendingIntent.getActivity(ctx, ID, open,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
        }
        return b.build();
    }
}
