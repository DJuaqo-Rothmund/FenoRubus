package org.rubus.fenorubus;

import android.Manifest;
import android.annotation.SuppressLint;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanRecord;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelUuid;
import android.util.Log;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.UUID;

/**
 * Estabilizadores Aochuan (Smart XE y parecidos) por Bluetooth LE, con el mismo protocolo que
 * su app oficial (ver web/aochuan/PROTOCOLO.md). Así funcionan todos los botones del mango:
 * disparador, rueda de zoom / enfoque y doble clic para cambiar de cámara, y no solo el
 * «volumen» del modo genérico.
 *
 * Dos familias de firmware, según el servicio GATT que tenga el equipo:
 *   Wenbang: FFE0 (escribir FFE1, avisos FFE2) · trama 55 dst src func len len payload chk
 *   Yangguo: FFD0 (escribir FFD1, avisos FFD2) · trama A5 5A tipo dir func(2) len(2) payload sum(2)
 *
 * Recuerda el último equipo: al abrir la cámara se vuelve a conectar solo.
 */
@SuppressLint("MissingPermission")
public class AeonGimbal {
    private static final String TAG = "AeonGimbal";
    private static final String PREFS = "aeon_gimbal", KEY_ADDR = "address", KEY_NAME = "name", KEY_DONE = "done_button";
    /** Botón que hace «Listo» (salir de la cámara) si no se eligió otro: botón 2, un clic. */
    private static final String DEFAULT_DONE = "2:1";

    private static UUID u(String s) { return UUID.fromString("0000" + s + "-0000-1000-8000-00805f9b34fb"); }

    private static final UUID WB_SVC = u("ffe0"), WB_WRITE = u("ffe1"), WB_NOTIFY = u("ffe2");
    private static final UUID YG_SVC = u("ffd0"), YG_WRITE = u("ffd1"), YG_NOTIFY = u("ffd2");
    private static final UUID CCCD = u("2902"), CCCD_YG = u("3002");
    private static final int NONE = 0, WENBANG = 1, YANGGUO = 2;

    /** Rueda: tipo. */
    public static final int FOCUS = 0, ZOOM = 1;

    public interface Listener {
        /** Estado para mostrar: 0 desconectado, 1 buscando / conectando, 2 conectado. */
        void onGimbalState(int state, String text);
        void onGimbalShutter();
        void onGimbalSwitchCamera();
        /** kind = ZOOM o FOCUS; dir = +1 (acercar), -1 (alejar) o 0 (soltó la rueda). */
        void onGimbalWheel(int kind, int dir);
        /** Un botón que no tiene acción asignada (para saber qué manda cada botón). */
        void onGimbalOther(String text);
        /** Bytes recibidos (solo con el diagnóstico activo). */
        void onGimbalRaw(String hex);
        /** No se reconoció ninguno por el nombre: elegir de la lista (luego llamar a choose). */
        void onGimbalChoose(String[] labels, BluetoothDevice[] devices);
        /** El botón elegido para «Listo»: salir de la cámara con las fotos sacadas. */
        void onGimbalDone();
        /** Se aprendió el botón para «Listo» (text = cuál), o null si no se pulsó ninguno a tiempo. */
        void onGimbalLearned(String text);
    }

    private final Context ctx;
    private final Listener listener;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final BluetoothAdapter adapter;
    private BluetoothLeScanner scanner;
    private BluetoothGatt gatt;
    private BluetoothGattCharacteristic writeChr;
    private int family = NONE;
    private final ArrayList<Byte> buf = new ArrayList<Byte>();
    private final ArrayList<ScanResult> found = new ArrayList<ScanResult>();
    private final ArrayList<ScanResult> others = new ArrayList<ScanResult>();   // otros equipos con nombre
    private boolean scanning = false, wanted = false, wasReady = false;
    private int fails = 0;
    private String deviceName = "";
    public boolean diagnostics = false;
    private boolean learning = false;

    /** El próximo botón que se pulse en el estabilizador queda como «Listo». */
    public void learnDoneButton() {
        learning = true;
        main.removeCallbacks(learnTimeout);
        main.postDelayed(learnTimeout, 15000);
    }

    private final Runnable learnTimeout = new Runnable() {
        public void run() {
            if (!learning) return;
            learning = false;
            listener.onGimbalLearned(null);
        }
    };

    /** true si el botón ya quedó atendido: se estaba aprendiendo (solo se guarda) o es «Listo». */
    private boolean doneButton(String key) {
        if (learning) {
            learning = false;
            main.removeCallbacks(learnTimeout);
            prefs().edit().putString(KEY_DONE, key).apply();
            listener.onGimbalLearned(key);
            return true;
        }
        if (key.equals(prefs().getString(KEY_DONE, DEFAULT_DONE))) {
            listener.onGimbalDone();
            return true;
        }
        return false;
    }

    public AeonGimbal(Context c, Listener l) {
        ctx = c.getApplicationContext();
        listener = l;
        BluetoothManager bm = (BluetoothManager) ctx.getSystemService(Context.BLUETOOTH_SERVICE);
        adapter = bm != null ? bm.getAdapter() : null;
    }

    // ------------------------------------------------------------------ permisos y estado
    public static String[] permissions() {
        if (Build.VERSION.SDK_INT >= 31) {
            return new String[]{Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT,
                    Manifest.permission.ACCESS_FINE_LOCATION};
        }
        return new String[]{Manifest.permission.ACCESS_FINE_LOCATION};
    }

    public static boolean hasPermissions(Context c) {
        String[] need = Build.VERSION.SDK_INT >= 31
                ? new String[]{Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT}
                : new String[]{Manifest.permission.ACCESS_FINE_LOCATION};
        for (String p : need) {
            if (c.checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED) return false;
        }
        return true;
    }

    private SharedPreferences prefs() { return ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE); }

    public boolean hasSaved() { return prefs().getString(KEY_ADDR, null) != null; }

    public String savedName() { return prefs().getString(KEY_NAME, ""); }

    public boolean isConnected() { return writeChr != null; }

    public boolean isActive() { return wanted; }

    private void state(final int s, final String text) {
        main.post(new Runnable() {
            public void run() { listener.onGimbalState(s, text); }
        });
    }

    // ------------------------------------------------------------------ conectar
    /** Conecta al equipo guardado o, si no hay, busca uno. */
    public void start() {
        if (adapter == null) {
            state(0, "Este teléfono no tiene Bluetooth");
            return;
        }
        if (!adapter.isEnabled()) {
            state(0, "Active el Bluetooth para usar el estabilizador");
            return;
        }
        wanted = true;
        String addr = prefs().getString(KEY_ADDR, null);
        // Vinculado en los ajustes de Bluetooth (sirve también fuera de la app, como control de
        // volumen): se usa esa misma conexión.
        if (fromSystem()) return;
        if (addr != null) {
            deviceName = savedName();
            connect(adapter.getRemoteDevice(addr));
        } else if (!fromSystem()) {
            scan();
        }
    }

    private static boolean nameLooksLikeGimbal(String n) {
        String l = n == null ? "" : n.toLowerCase(Locale.ROOT);
        return l.startsWith("smart") || l.startsWith("stalibizer") || l.startsWith("aochuan") || l.contains("smart x")
                || l.contains("smartx") || l.startsWith("xe") || l.contains("gimbal");
    }

    /** Si el estabilizador ya está vinculado o conectado al teléfono (modo «control de volumen»),
     *  no se anuncia y la búsqueda no lo ve: se toma de ahí directamente. */
    private boolean fromSystem() {
        ArrayList<BluetoothDevice> cands = new ArrayList<BluetoothDevice>();
        try {
            BluetoothManager bm = (BluetoothManager) ctx.getSystemService(Context.BLUETOOTH_SERVICE);
            if (bm != null) cands.addAll(bm.getConnectedDevices(BluetoothProfile.GATT));
        } catch (Exception ignored) { }
        try { cands.addAll(adapter.getBondedDevices()); } catch (Exception ignored) { }
        String saved = prefs().getString(KEY_ADDR, "");
        for (BluetoothDevice d : cands) {
            String n = d.getName();
            if (nameLooksLikeGimbal(n) || d.getAddress().equals(saved)) {
                choose(d, n);
                return true;
            }
        }
        return false;
    }

    /** Conectar al equipo elegido (y recordarlo). */
    public void choose(BluetoothDevice d, String n) {
        wanted = true;
        deviceName = n == null ? "" : n;
        prefs().edit().putString(KEY_ADDR, d.getAddress()).putString(KEY_NAME, deviceName).apply();
        connect(d);
    }

    /** Olvida el equipo guardado y busca otro. */
    public void searchAgain() {
        prefs().edit().remove(KEY_ADDR).remove(KEY_NAME).apply();
        closeGatt();
        start();
    }

    public void stop() {
        wanted = false;
        stopScan();
        closeGatt();
        main.removeCallbacksAndMessages(null);
        state(0, "Estabilizador desconectado");
    }

    private static boolean looksLikeGimbal(ScanResult r) {
        ScanRecord rec = r.getScanRecord();
        if (rec != null && rec.getServiceUuids() != null) {
            for (ParcelUuid p : rec.getServiceUuids()) {
                UUID x = p.getUuid();
                if (x.equals(WB_SVC) || x.equals(YG_SVC)) return true;
            }
        }
        return nameLooksLikeGimbal(name(r));
    }

    private static String name(ScanResult r) {
        String n = r.getDevice().getName();
        if ((n == null || n.isEmpty()) && r.getScanRecord() != null) n = r.getScanRecord().getDeviceName();
        return n == null ? "" : n;
    }

    private final ScanCallback scanCb = new ScanCallback() {
        @Override
        public void onScanResult(int type, ScanResult r) {
            if (!looksLikeGimbal(r)) {
                if (name(r).isEmpty()) return;
                for (ScanResult o : others) if (o.getDevice().getAddress().equals(r.getDevice().getAddress())) return;
                others.add(r);
                return;
            }
            for (int i = 0; i < found.size(); i++) {
                if (found.get(i).getDevice().getAddress().equals(r.getDevice().getAddress())) {
                    found.set(i, r);
                    return;
                }
            }
            found.add(r);
            state(1, "Encontrado: " + name(r) + "…");
        }

        @Override
        public void onScanFailed(int code) {
            scanning = false;
            state(0, "No se pudo buscar por Bluetooth (error " + code + ")");
        }
    };

    private void scan() {
        scanner = adapter.getBluetoothLeScanner();
        if (scanner == null) {
            state(0, "Active el Bluetooth para usar el estabilizador");
            return;
        }
        found.clear();
        others.clear();
        scanning = true;
        state(1, "Buscando el estabilizador… (enciéndalo cerca del teléfono)");
        ScanSettings st = new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build();
        try {
            scanner.startScan(null, st, scanCb);
        } catch (Exception e) {
            scanning = false;
            state(0, "No se pudo buscar: " + e.getMessage());
            return;
        }
        main.postDelayed(new Runnable() {
            public void run() { endScan(); }
        }, 6000);
    }

    private void stopScan() {
        if (scanning && scanner != null) {
            try { scanner.stopScan(scanCb); } catch (Exception ignored) { }
        }
        scanning = false;
    }

    /** Al terminar la búsqueda: el que tenga mejor señal. */
    private void endScan() {
        stopScan();
        if (!wanted) return;
        if (found.isEmpty() && !others.isEmpty()) {
            // Ninguno con nombre conocido: que la persona elija (puede que el XE se llame distinto).
            String[] labels = new String[others.size()];
            BluetoothDevice[] devs = new BluetoothDevice[others.size()];
            for (int i = 0; i < others.size(); i++) {
                labels[i] = name(others.get(i)) + "  (" + others.get(i).getRssi() + " dBm)";
                devs[i] = others.get(i).getDevice();
            }
            wanted = false;
            state(0, "Elija el estabilizador de la lista");
            listener.onGimbalChoose(labels, devs);
            return;
        }
        if (found.isEmpty()) {
            state(0, "No se encontró el estabilizador. Si está vinculado al teléfono como control (modo volumen), "
                    + "desvincúlelo en Ajustes › Bluetooth, apáguelo y enciéndalo, y toque el ícono otra vez"
                    + (Build.VERSION.SDK_INT < 31 ? " (con la ubicación del teléfono activada)" : ""));
            wanted = false;
            return;
        }
        ScanResult best = found.get(0);
        for (ScanResult r : found) if (r.getRssi() > best.getRssi()) best = r;
        deviceName = name(best);
        prefs().edit().putString(KEY_ADDR, best.getDevice().getAddress()).putString(KEY_NAME, deviceName).apply();
        connect(best.getDevice());
    }

    private void connect(BluetoothDevice d) {
        closeGatt();
        state(1, "Conectando con " + (deviceName.isEmpty() ? "el estabilizador" : deviceName) + "…");
        try {
            gatt = Build.VERSION.SDK_INT >= 23
                    ? d.connectGatt(ctx, false, gattCb, BluetoothDevice.TRANSPORT_LE)
                    : d.connectGatt(ctx, false, gattCb);
        } catch (Exception e) {
            state(0, "No se pudo conectar: " + e.getMessage());
        }
    }

    private void closeGatt() {
        main.removeCallbacks(poll);
        wasReady = false;
        writeChr = null;
        family = NONE;
        buf.clear();
        if (gatt != null) {
            try { gatt.disconnect(); } catch (Exception ignored) { }
            try { gatt.close(); } catch (Exception ignored) { }
            gatt = null;
        }
    }

    private final Runnable reconnect = new Runnable() {
        public void run() { if (wanted && gatt == null) start(); }
    };

    /** Consulta de estado cada 5 s (como la app oficial): mantiene viva la conexión. */
    private final Runnable poll = new Runnable() {
        public void run() {
            if (writeChr == null) return;
            send(family == WENBANG ? wbFrame(0x51, new int[0], 0x02, 0x0B) : ygFrame(0x800F, new int[]{0}));
            main.postDelayed(this, 5000);
        }
    };

    private final BluetoothGattCallback gattCb = new BluetoothGattCallback() {
        @Override
        public void onConnectionStateChange(final BluetoothGatt g, int status, int newState) {
            if (newState == BluetoothProfile.STATE_CONNECTED) {
                main.post(new Runnable() {
                    public void run() { g.discoverServices(); }
                });
            } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                main.post(new Runnable() {
                    public void run() {
                        if (g != gatt) return;
                        boolean neverReady = !wasReady;
                        closeGatt();
                        if (wanted && neverReady && ++fails >= 2) {
                            // No se pudo hablar con él: se olvida y se busca de nuevo.
                            fails = 0;
                            prefs().edit().remove(KEY_ADDR).remove(KEY_NAME).apply();
                            scan();
                        } else if (wanted) {
                            state(1, "Estabilizador desconectado · reintentando…");
                            main.postDelayed(reconnect, 3000);
                        }
                    }
                });
            }
        }

        @Override
        public void onServicesDiscovered(final BluetoothGatt g, int status) {
            main.post(new Runnable() {
                public void run() { setup(g); }
            });
        }

        @Override
        public void onDescriptorWrite(BluetoothGatt g, BluetoothGattDescriptor d, int status) {
            main.post(new Runnable() {
                public void run() { ready(); }
            });
        }

        @Override
        @SuppressWarnings("deprecation")
        public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic c) {
            if (Build.VERSION.SDK_INT >= 33) return;            // llega por el método nuevo
            final byte[] v = c.getValue();
            if (v != null) main.post(new Runnable() {
                public void run() { onData(v); }
            });
        }

        @Override
        public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic c, final byte[] v) {
            if (v != null) main.post(new Runnable() {
                public void run() { onData(v); }
            });
        }
    };

    @SuppressWarnings("deprecation")
    private void setup(BluetoothGatt g) {
        if (g != gatt) return;
        BluetoothGattService s = g.getService(WB_SVC);
        int fam = WENBANG;
        UUID w = WB_WRITE, n = WB_NOTIFY;
        if (s == null) {
            s = g.getService(YG_SVC);
            fam = YANGGUO;
            w = YG_WRITE;
            n = YG_NOTIFY;
        }
        if (s == null) {
            state(0, "Ese equipo no es un estabilizador compatible");
            prefs().edit().remove(KEY_ADDR).remove(KEY_NAME).apply();
            wanted = false;
            closeGatt();
            return;
        }
        BluetoothGattCharacteristic wc = s.getCharacteristic(w), nc = s.getCharacteristic(n);
        if (wc == null || nc == null) {
            state(0, "El estabilizador no ofrece los canales esperados");
            closeGatt();
            return;
        }
        family = fam;
        writeChr = wc;
        g.setCharacteristicNotification(nc, true);
        BluetoothGattDescriptor d = nc.getDescriptor(CCCD);
        if (d == null) d = nc.getDescriptor(CCCD_YG);
        if (d == null) {
            ready();
            return;
        }
        byte[] on = (nc.getProperties() & BluetoothGattCharacteristic.PROPERTY_NOTIFY) != 0
                ? BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE : BluetoothGattDescriptor.ENABLE_INDICATION_VALUE;
        boolean ok;
        if (Build.VERSION.SDK_INT >= 33) {
            ok = g.writeDescriptor(d, on) == BluetoothGatt.GATT_SUCCESS;
        } else {
            d.setValue(on);
            ok = g.writeDescriptor(d);
        }
        if (!ok) ready();
    }

    private void ready() {
        if (writeChr == null) return;
        main.removeCallbacks(poll);
        wasReady = true;
        fails = 0;
        String n = deviceName.isEmpty() ? "Estabilizador" : deviceName;
        state(2, n + " conectado · todos los botones activos");
        main.post(poll);
    }

    // ------------------------------------------------------------------ tramas
    static byte[] wbFrame(int func, int[] payload, int dst, int src) {
        byte[] f = new byte[payload.length + 7];
        f[0] = 0x55;
        f[1] = (byte) dst;
        f[2] = (byte) src;
        f[3] = (byte) func;
        f[4] = (byte) payload.length;
        f[5] = (byte) payload.length;
        for (int i = 0; i < payload.length; i++) f[6 + i] = (byte) payload[i];
        int s = 0;
        for (int i = 1; i < f.length - 1; i++) s += f[i] & 0xFF;
        f[f.length - 1] = (byte) s;
        return f;
    }

    static byte[] ygFrame(int func, int[] payload) {
        byte[] f = new byte[payload.length + 10];
        f[0] = (byte) 0xA5;
        f[1] = 0x5A;
        f[2] = 0x03;
        f[3] = 0x01;
        f[4] = (byte) (func >> 8);
        f[5] = (byte) func;
        f[6] = (byte) (payload.length >> 8);
        f[7] = (byte) payload.length;
        int s = 0;
        for (int i = 0; i < payload.length; i++) {
            f[8 + i] = (byte) payload[i];
            s += payload[i] & 0xFF;
        }
        f[f.length - 2] = (byte) (s >> 8);
        f[f.length - 1] = (byte) s;
        return f;
    }

    /** Recentrar el estabilizador. */
    public void recenter() {
        if (writeChr == null) return;
        send(family == WENBANG ? wbFrame(0x30, new int[]{0}, 0x02, 0x0B) : ygFrame(0x4005, new int[]{1}));
    }

    @SuppressWarnings("deprecation")
    private void send(byte[] bytes) {
        if (gatt == null || writeChr == null) return;
        int type = (writeChr.getProperties() & BluetoothGattCharacteristic.PROPERTY_WRITE_NO_RESPONSE) != 0
                ? BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE : BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT;
        try {
            if (Build.VERSION.SDK_INT >= 33) {
                gatt.writeCharacteristic(writeChr, bytes, type);
            } else {
                writeChr.setWriteType(type);
                writeChr.setValue(bytes);
                gatt.writeCharacteristic(writeChr);
            }
        } catch (Exception e) {
            Log.w(TAG, "send", e);
        }
    }

    static String hex(List<Byte> b) {
        StringBuilder sb = new StringBuilder();
        for (Byte x : b) sb.append(String.format(Locale.ROOT, "%02X ", x & 0xFF));
        return sb.toString().trim();
    }

    private int at(int i) { return buf.get(i) & 0xFF; }

    /** Reensambla las tramas (pueden llegar partidas o varias juntas). */
    private void onData(byte[] chunk) {
        for (byte b : chunk) buf.add(b);
        if (buf.size() > 512) buf.clear();
        while (!buf.isEmpty()) {
            if (family == WENBANG) {
                int i = buf.indexOf((byte) 0x55);
                if (i < 0) { buf.clear(); return; }
                if (i > 0) buf.subList(0, i).clear();
                if (buf.size() < 7) return;
                int len = at(4) + 7;
                if (buf.size() < len) return;
                List<Byte> sub = buf.subList(0, len);
                ArrayList<Byte> fr = new ArrayList<Byte>(sub);
                sub.clear();
                handleWB(fr);
            } else if (family == YANGGUO) {
                int i = -1;
                for (int k = 0; k + 1 < buf.size(); k++) {
                    if (at(k) == 0xA5 && at(k + 1) == 0x5A) { i = k; break; }
                }
                if (i < 0) { if (buf.size() > 1) buf.subList(0, buf.size() - 1).clear(); return; }
                if (i > 0) buf.subList(0, i).clear();
                if (buf.size() < 10) return;
                int len = ((at(6) << 8) | at(7)) + 10;
                if (buf.size() < len) return;
                List<Byte> sub = buf.subList(0, len);
                ArrayList<Byte> fr = new ArrayList<Byte>(sub);
                sub.clear();
                handleYG(fr);
            } else {
                buf.clear();
                return;
            }
        }
    }

    private static int u8(List<Byte> f, int i) { return f.get(i) & 0xFF; }

    private static String click(int st) {
        switch (st) {
            case 1: return "clic";
            case 2: return "doble clic";
            case 3: return "triple clic";
            case 6: return "pulsación larga";
            default: return "estado " + st;
        }
    }

    private void handleWB(List<Byte> f) {
        int func = u8(f, 3);
        if (diagnostics && func != 0x51 && func != 0x00) listener.onGimbalRaw(hex(f));
        if (func == 0x84 && f.size() >= 9) {                       // botón
            int id = u8(f, 6), st = u8(f, 7);
            if (doneButton(id + ":" + st)) return;
            if ((id == 3 || id == 4) && st == 1) listener.onGimbalShutter();
            else if ((id == 3 && st == 2) || (id == 4 && st == 3) || (id == 2 && st == 2)) listener.onGimbalSwitchCamera();
            else listener.onGimbalOther("Botón " + id + " · " + click(st) + " (sin uso)");
        } else if (func == 0x86 && f.size() >= 9) {                // rueda
            int kind = u8(f, 6), v = u8(f, 7);
            listener.onGimbalWheel(kind == 1 ? ZOOM : FOCUS, v == 0 ? 0 : v == 0xFD ? 1 : -1);
        }
    }

    private void handleYG(List<Byte> f) {
        int func = (u8(f, 4) << 8) | u8(f, 5);
        if (diagnostics && func != 0x800F && func != 0x8018) listener.onGimbalRaw(hex(f));
        List<Byte> p = f.subList(8, f.size() - 2);
        boolean ack = func == 0x800F || func == 0x8018 || func == 0x400C;
        if (!ack && doneButton(String.format(Locale.ROOT, "f%04X", func))) return;
        if (func == 0x401A) listener.onGimbalShutter();
        else if (func == 0x401B) listener.onGimbalSwitchCamera();
        else if (func == 0x400C && p.size() >= 2) {
            int kind = p.get(0) & 0xFF, v = p.get(1);                 // con signo
            listener.onGimbalWheel(kind == 1 ? ZOOM : FOCUS, v == 0 ? 0 : v < 0 ? 1 : -1);
        }
    }
}
