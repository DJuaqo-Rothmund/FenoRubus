package org.rubus.fenorubus;

import android.app.Activity;
import android.app.Dialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;

/**
 * Ajustes del estabilizador (Smart XE) dentro de la cámara: qué hace cada botón del mango,
 * qué controla la rueda (enfoque, exposición o zoom) y su sensibilidad.
 *
 * Cada acción guarda la lista de botones que la disparan («3:1» = botón 3, un clic; ver
 * AeonGimbal.label). Para asignar uno: tocar la acción y pulsar el botón en el estabilizador.
 */
public class GimbalSettings {
    public static final String SHUTTER = "shutter", SWITCH = "switch", DONE = "done", WHEEL = "wheel_mode",
            RECENTER = "recenter", FLASH = "flash", GRID = "grid";
    static final String[] ACTIONS = {SHUTTER, SWITCH, DONE, WHEEL, RECENTER, FLASH, GRID};
    static final String[] NAMES = {"Sacar foto", "Cambiar de cámara", "Listo (salir de la cámara)",
            "Cambiar función de la rueda", "Recentrar el estabilizador", "Flash", "Cuadrícula"};
    /** Lo que hace la app oficial con los botones del grupo del Smart XE. */
    static final String[] DEFAULTS = {"3:1,4:1,f401A", "3:2,4:3,2:2,f401B", "2:1", "", "", "", ""};

    public static final int W_FOCUS = 0, W_EXPOSURE = 1, W_ZOOM = 2;
    static final String[] WHEEL_NAMES = {"Enfoque", "Exposición", "Zoom"};

    private static final int GOLD = 0xFFF2C14E, SHEET = 0xF2181818, LINE = 0x22FFFFFF, MUTED = 0x99FFFFFF;

    private final SharedPreferences p;

    public GimbalSettings(Context c) {
        p = c.getSharedPreferences(AeonGimbal.PREFS, Context.MODE_PRIVATE);
    }

    // ------------------------------------------------------------------ datos
    private static int index(String action) {
        for (int i = 0; i < ACTIONS.length; i++) if (ACTIONS[i].equals(action)) return i;
        return -1;
    }

    public String keys(String action) {
        return p.getString("btn_" + action, DEFAULTS[index(action)]);
    }

    /** La acción de un botón, o null si no tiene. */
    public String actionFor(String key) {
        for (String a : ACTIONS) {
            for (String k : keys(a).split(",")) if (k.equals(key)) return a;
        }
        return null;
    }

    /** El botón queda solo para esa acción (se quita de las demás). */
    public void assign(String action, String key) {
        SharedPreferences.Editor e = p.edit();
        for (String a : ACTIONS) {
            if (a.equals(action)) continue;
            StringBuilder sb = new StringBuilder();
            for (String k : keys(a).split(",")) {
                if (k.isEmpty() || k.equals(key)) continue;
                if (sb.length() > 0) sb.append(',');
                sb.append(k);
            }
            e.putString("btn_" + a, sb.toString());
        }
        e.putString("btn_" + action, key).apply();
    }

    public void clear(String action) { p.edit().putString("btn_" + action, "").apply(); }

    public void resetButtons() {
        SharedPreferences.Editor e = p.edit();
        for (String a : ACTIONS) e.remove("btn_" + a);
        e.apply();
    }

    public int wheelMode() { return p.getInt("wheel_mode", W_FOCUS); }

    public void setWheelMode(int m) { p.edit().putInt("wheel_mode", m).apply(); }

    /** Sensibilidad de la rueda, de 1 (fina) a 10 (rápida). */
    public int sensitivity() { return p.getInt("wheel_sens", 5); }

    public void setSensitivity(int s) { p.edit().putInt("wheel_sens", Math.max(1, Math.min(10, s))).apply(); }

    /** Texto de los botones de una acción («Botón 3 · clic, Botón 4 · clic»), sin los del otro firmware. */
    String describe(String action) {
        StringBuilder sb = new StringBuilder();
        for (String k : keys(action).split(",")) {
            if (k.isEmpty() || k.startsWith("f4")) {
                if (!k.isEmpty() && !DEFAULTS[index(action)].contains(k)) {
                    if (sb.length() > 0) sb.append(", ");
                    sb.append(AeonGimbal.label(k));
                }
                continue;
            }
            if (sb.length() > 0) sb.append(", ");
            sb.append(AeonGimbal.label(k));
        }
        return sb.length() == 0 ? "Sin asignar" : sb.toString();
    }

    // ------------------------------------------------------------------ pantalla
    /** Lo que la cámara hace por los ajustes. */
    public interface Host {
        boolean gimbalConnected();
        String gimbalName();
        void recenter();
        boolean diagnostics();
        void setDiagnostics(boolean on);
        void searchAgain();
        void disconnect();
        void wheelModeChanged();
    }

    /** Panel abierto: recibe los botones del estabilizador (para asignarlos o mostrar cuál se pulsó). */
    public class Panel {
        final Dialog dialog;
        final Host host;
        final Activity act;
        final TextView[] values = new TextView[ACTIONS.length];
        final TextView[] chips = new TextView[WHEEL_NAMES.length];
        TextView status, diag, sensLabel;
        String learning = null;

        Panel(Activity a, Host h) {
            act = a;
            host = h;
            dialog = new Dialog(a);
            dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
            dialog.setContentView(build());
            Window w = dialog.getWindow();
            if (w != null) {
                w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
                w.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                w.setGravity(Gravity.BOTTOM);
                w.addFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND);
                w.setDimAmount(.35f);
            }
            refresh();
        }

        public boolean isShowing() { return dialog.isShowing(); }

        public void dismiss() { dialog.dismiss(); }

        int dp(float v) {
            return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, act.getResources().getDisplayMetrics());
        }

        GradientDrawable round(int color, float r, int stroke, int strokeColor) {
            GradientDrawable g = new GradientDrawable();
            g.setColor(color);
            g.setCornerRadius(r);
            if (stroke > 0) g.setStroke(stroke, strokeColor);
            return g;
        }

        TextView text(String s, float size, int color, boolean bold) {
            TextView t = new TextView(act);
            t.setText(s);
            t.setTextSize(size);
            t.setTextColor(color);
            if (bold) t.setTypeface(null, android.graphics.Typeface.BOLD);
            return t;
        }

        void section(LinearLayout box, String title) {
            TextView t = text(title, 12, GOLD, true);
            t.setLetterSpacing(.12f);
            t.setPadding(0, dp(18), 0, dp(6));
            box.addView(t);
        }

        View divider() {
            View v = new View(act);
            v.setBackgroundColor(LINE);
            v.setLayoutParams(new LinearLayout.LayoutParams(-1, Math.max(1, dp(.6f))));
            return v;
        }

        /** Fila: nombre a la izquierda, valor a la derecha. */
        TextView row(LinearLayout box, String name, View.OnClickListener click, View.OnLongClickListener longClick) {
            LinearLayout r = new LinearLayout(act);
            r.setGravity(Gravity.CENTER_VERTICAL);
            r.setPadding(0, dp(12), 0, dp(12));
            r.setClickable(true);
            r.setOnClickListener(click);
            if (longClick != null) r.setOnLongClickListener(longClick);
            TypedValue tv = new TypedValue();
            act.getTheme().resolveAttribute(android.R.attr.selectableItemBackground, tv, true);
            if (tv.resourceId != 0) r.setForeground(act.getDrawable(tv.resourceId));
            TextView n = text(name, 15, Color.WHITE, false);
            r.addView(n, new LinearLayout.LayoutParams(0, -2, 1));
            TextView v = text("", 13, MUTED, false);
            v.setGravity(Gravity.END);
            v.setMaxWidth(dp(170));
            r.addView(v, new LinearLayout.LayoutParams(-2, -2));
            box.addView(r);
            box.addView(divider());
            return v;
        }

        View build() {
            ScrollView scroll = new ScrollView(act);
            scroll.setBackground(round(SHEET, dp(22), 0, 0));
            LinearLayout box = new LinearLayout(act);
            box.setOrientation(LinearLayout.VERTICAL);
            box.setPadding(dp(22), dp(10), dp(22), dp(18));
            scroll.addView(box);

            View grip = new View(act);                       // tirador del panel
            grip.setBackground(round(0x55FFFFFF, dp(2), 0, 0));
            LinearLayout.LayoutParams gl = new LinearLayout.LayoutParams(dp(36), dp(4));
            gl.gravity = Gravity.CENTER_HORIZONTAL;
            gl.setMargins(0, 0, 0, dp(12));
            box.addView(grip, gl);

            box.addView(text(host.gimbalName(), 20, Color.WHITE, true));
            status = text("", 13, MUTED, false);
            status.setPadding(0, dp(2), 0, 0);
            box.addView(status);

            // ---- botones
            section(box, "BOTONES");
            for (int i = 0; i < ACTIONS.length; i++) {
                final String a = ACTIONS[i];
                values[i] = row(box, NAMES[i], new View.OnClickListener() {
                    public void onClick(View v) { startLearning(a); }
                }, new View.OnLongClickListener() {
                    public boolean onLongClick(View v) {
                        clear(a);
                        learning = null;
                        status.setText(nameOf(a) + ": sin botón");
                        refresh();
                        return true;
                    }
                });
            }
            TextView hint = text("Toque una acción y pulse el botón del Smart XE. Mantenga presionada una acción para quitarle el botón.",
                    12, MUTED, false);
            hint.setPadding(0, dp(8), 0, 0);
            box.addView(hint);

            // ---- rueda
            section(box, "RUEDA");
            box.addView(text("La rueda de enfoque controla:", 14, Color.WHITE, false));
            LinearLayout chipRow = new LinearLayout(act);
            chipRow.setPadding(0, dp(8), 0, dp(4));
            for (int i = 0; i < WHEEL_NAMES.length; i++) {
                final int m = i;
                TextView c = text(WHEEL_NAMES[i], 14, Color.WHITE, false);
                c.setGravity(Gravity.CENTER);
                c.setPadding(dp(8), dp(9), dp(8), dp(9));
                c.setClickable(true);
                c.setOnClickListener(new View.OnClickListener() {
                    public void onClick(View v) {
                        setWheelMode(m);
                        host.wheelModeChanged();
                        refresh();
                    }
                });
                LinearLayout.LayoutParams cl = new LinearLayout.LayoutParams(0, -2, 1);
                cl.setMargins(i == 0 ? 0 : dp(4), 0, i == WHEEL_NAMES.length - 1 ? 0 : dp(4), 0);
                chipRow.addView(c, cl);
                chips[i] = c;
            }
            box.addView(chipRow);
            TextView expHint = text("Exposición: aclara u oscurece la imagen (luces y sombras).", 12, MUTED, false);
            expHint.setPadding(0, dp(2), 0, dp(10));
            box.addView(expHint);
            sensLabel = text("", 14, Color.WHITE, false);
            box.addView(sensLabel);
            SeekBar sens = new SeekBar(act);
            sens.setMax(9);
            sens.setProgress(sensitivity() - 1);
            sens.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
                public void onProgressChanged(SeekBar s, int v, boolean user) {
                    if (user) {
                        setSensitivity(v + 1);
                        refresh();
                    }
                }
                public void onStartTrackingTouch(SeekBar s) {}
                public void onStopTrackingTouch(SeekBar s) {}
            });
            LinearLayout.LayoutParams sl = new LinearLayout.LayoutParams(-1, dp(40));
            box.addView(sens, sl);

            // ---- estabilizador
            section(box, "ESTABILIZADOR");
            row(box, "Recentrar", new View.OnClickListener() {
                public void onClick(View v) {
                    host.recenter();
                    status.setText("Recentrando…");
                }
            }, null);
            diag = row(box, "Diagnóstico (ver lo que manda)", new View.OnClickListener() {
                public void onClick(View v) {
                    host.setDiagnostics(!host.diagnostics());
                    refresh();
                }
            }, null);
            row(box, "Restablecer botones", new View.OnClickListener() {
                public void onClick(View v) {
                    resetButtons();
                    learning = null;
                    status.setText("Botones como en la app oficial");
                    refresh();
                }
            }, null);
            row(box, "Buscar otro estabilizador", new View.OnClickListener() {
                public void onClick(View v) {
                    dismiss();
                    host.searchAgain();
                }
            }, null);
            row(box, "Desconectar", new View.OnClickListener() {
                public void onClick(View v) {
                    dismiss();
                    host.disconnect();
                }
            }, null);

            TextView close = text("Cerrar", 16, Color.BLACK, true);
            close.setGravity(Gravity.CENTER);
            close.setBackground(round(GOLD, dp(24), 0, 0));
            close.setClickable(true);
            close.setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) { dismiss(); }
            });
            LinearLayout.LayoutParams cl = new LinearLayout.LayoutParams(-1, dp(48));
            cl.setMargins(0, dp(18), 0, 0);
            box.addView(close, cl);

            // el panel no pasa de 3/4 de la pantalla (se desplaza)
            int maxH = (int) (act.getResources().getDisplayMetrics().heightPixels * .78f);
            scroll.setLayoutParams(new ViewGroup.LayoutParams(-1, -2));
            final ScrollView sv = scroll;
            sv.addOnLayoutChangeListener(new View.OnLayoutChangeListener() {
                boolean done = false;
                public void onLayoutChange(View v, int l, int t, int r, int b, int ol, int ot, int or, int ob) {
                    if (done || b - t <= maxH) return;
                    done = true;
                    ViewGroup.LayoutParams lp = sv.getLayoutParams();
                    lp.height = maxH;
                    sv.setLayoutParams(lp);
                }
            });
            return scroll;
        }

        String nameOf(String action) { return NAMES[index(action)]; }

        void startLearning(String a) {
            if (!host.gimbalConnected()) {
                status.setText("Conecte el estabilizador para asignar botones");
                return;
            }
            learning = a;
            status.setText("Pulse en el Smart XE el botón para «" + nameOf(a) + "»…");
            refresh();
        }

        /** Un botón del estabilizador con el panel abierto. */
        public void pressed(String key, String label) {
            if (learning != null) {
                assign(learning, key);
                status.setText(nameOf(learning) + " → " + label);
                learning = null;
                refresh();
                return;
            }
            String a = actionFor(key);
            status.setText("Pulsó: " + label + (a != null ? " (" + nameOf(a) + ")" : " (sin uso)"));
        }

        public void refresh() {
            if (learning == null && status.getText().length() == 0) {
                status.setText(host.gimbalConnected() ? "Conectado · toque una acción para cambiar su botón"
                        : "Sin conectar");
            }
            for (int i = 0; i < ACTIONS.length; i++) {
                boolean l = ACTIONS[i].equals(learning);
                values[i].setText(l ? "Pulse el botón…" : describe(ACTIONS[i]));
                values[i].setTextColor(l ? GOLD : MUTED);
            }
            int m = wheelMode();
            for (int i = 0; i < chips.length; i++) {
                boolean on = i == m;
                chips[i].setTextColor(on ? Color.BLACK : Color.WHITE);
                chips[i].setTypeface(null, on ? android.graphics.Typeface.BOLD : android.graphics.Typeface.NORMAL);
                chips[i].setBackground(on ? round(GOLD, dp(20), 0, 0) : round(0x1FFFFFFF, dp(20), 0, 0));
            }
            int s = sensitivity();
            sensLabel.setText("Sensibilidad de la rueda: " + s + (s <= 3 ? " (fina)" : s >= 8 ? " (rápida)" : ""));
            diag.setText(host.diagnostics() ? "Activado" : "Apagado");
            diag.setTextColor(host.diagnostics() ? GOLD : MUTED);
        }
    }

    public Panel show(Activity a, Host h) {
        Panel panel = new Panel(a, h);
        panel.dialog.show();
        return panel;
    }
}
