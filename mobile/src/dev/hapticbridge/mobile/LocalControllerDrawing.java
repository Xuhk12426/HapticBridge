package dev.hapticbridge.mobile;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.util.Xml;
import android.view.MotionEvent;
import android.view.View;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.xmlpull.v1.XmlPullParser;

/** Android renderer for the same attributed component artwork as the Windows tester. */
final class LocalControllerDrawing extends View {
    private static final int SHELL = 0xffdce5f2, BORDER = 0xff8397b4, CONTROL = 0xff415575;
    private static final int SHADOW = 0xff101726, LIGHT = 0xffe9f2ff, MINT = 0xff8de2d4;
    private static final Pattern TOKEN = Pattern.compile("[MmlcZz]|-?(?:[0-9]+(?:\\.[0-9]*)?|\\.[0-9]+)");
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF bounds = new RectF();
    private final Map<String, Path> art = new HashMap<>();
    private final ArrayList<Path> symbols = new ArrayList<>();
    private final RectF pad = new RectF();
    private ControllerReports.State input = ControllerReports.UNAVAILABLE;
    private final int[] touchIds = {-1, -1};
    private final float[] touchX = new float[2], touchY = new float[2];
    private static final String[] DIRECTIONS = {"dpad-up", "dpad-right", "dpad-down", "dpad-left"};
    private boolean systemButton;
    private int accent = 0xff438fff;
    private float scale, ox, oy;

    LocalControllerDrawing(Context context) {
        super(context);
        setContentDescription("DualSense controller input diagram and local touchpad");
        try (InputStream svg = context.getAssets().open("DualSense.svg")) {
            load(svg);
            art.get("touchpad").computeBounds(pad, true);
        } catch (Exception error) {
            throw new IllegalStateException("Could not load the bundled controller artwork.", error);
        }
    }

    void accent(int color) { accent = color; invalidate(); }

    void display(ControllerReports.State state) {
        if (input == state) return;
        input = state;
        if (!state.attached) systemButton = false;
        invalidate();
    }

    void systemButton(boolean pressed) { systemButton = pressed; invalidate(); }

    void clearTouches() {
        touchIds[0] = touchIds[1] = -1;
        invalidate();
    }

    @Override protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        scale = Math.min(getWidth() / 1117f, getHeight() / 892f) * .94f;
        if (scale <= 0) return;
        ox = (getWidth() - 1117 * scale) / 2;
        oy = (getHeight() - 892 * scale) / 2;
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(0xff111722);
        bounds.set(0, 0, getWidth(), getHeight());
        canvas.drawRoundRect(bounds, 18, 18, paint);
        canvas.save();
        canvas.translate(ox, oy);
        canvas.scale(scale, scale);
        part(canvas, "border1", 0, BORDER); part(canvas, "border2", 0, BORDER);
        part(canvas, "border3", 0, BORDER);
        trigger(canvas, "l2", input.lt); trigger(canvas, "r2", input.rt);
        part(canvas, "left-hat", SHELL, BORDER); part(canvas, "right-hat", SHELL, BORDER);
        key(canvas, "l1", 0x100); key(canvas, "r1", 0x200);
        key(canvas, "create", 0x1000); key(canvas, "options", 0x2000);
        part(canvas, "create-icon", 0, CONTROL); part(canvas, "options-icon", 0, CONTROL);
        for (int i = 0; i < DIRECTIONS.length; i++) {
            int distance = (input.hat - i * 2 + 8) % 8;
            part(canvas, DIRECTIONS[i], input.hat < 8 && (distance <= 1 || distance == 7) ? accent : CONTROL, BORDER);
        }
        key(canvas, "triangle", 0x80); key(canvas, "circle", 0x40);
        key(canvas, "cross", 0x20); key(canvas, "rect", 0x10);
        for (Path symbol : symbols) draw(canvas, symbol, 0, LIGHT);
        part(canvas, "ps", systemButton ? accent : CONTROL, 0);
        part(canvas, "mute", CONTROL, 0);
        stick(canvas, "l3", input.lx, input.ly, 0x4000);
        stick(canvas, "r3", input.rx, input.ry, 0x8000);
        part(canvas, "touchpad", SHADOW, BORDER);
        for (int i = 0; i < touchIds.length; i++) {
            if (touchIds[i] == -1) continue;
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(i == 0 ? 0xff438fff : MINT);
            canvas.drawCircle(touchX[i], touchY[i], 12, paint);
        }
        canvas.restore();
    }

    private void stick(Canvas canvas, String id, int x, int y, int click) {
        part(canvas, id + "-border", SHADOW, BORDER);
        canvas.save();
        canvas.translate((x - 128) * .166f, (y - 128) * .166f);
        key(canvas, id, click);
        canvas.restore();
    }

    private void trigger(Canvas canvas, String id, int value) {
        part(canvas, id, CONTROL, BORDER);
        if (value == 0) return;
        Path path = art.get(id);
        path.computeBounds(bounds, true);
        canvas.save();
        canvas.clipPath(path);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(accent);
        canvas.drawRect(bounds.left, bounds.bottom - bounds.height() * value / 255f, bounds.right, bounds.bottom, paint);
        canvas.restore();
    }

    private void key(Canvas canvas, String id, int mask) {
        part(canvas, id, (input.buttons & mask) == 0 ? CONTROL : accent, BORDER);
    }

    private void part(Canvas canvas, String id, int fill, int stroke) {
        draw(canvas, art.get(id), fill, stroke);
    }

    private void draw(Canvas canvas, Path path, int fill, int stroke) {
        if (fill != 0) {
            paint.setStyle(Paint.Style.FILL); paint.setColor(fill); canvas.drawPath(path, paint);
        }
        if (stroke != 0) {
            paint.setStyle(Paint.Style.STROKE); paint.setColor(stroke);
            paint.setStrokeWidth(4); canvas.drawPath(path, paint);
        }
    }

    @Override public boolean onTouchEvent(MotionEvent event) {
        if (scale <= 0) return false;
        int action = event.getActionMasked(), index = event.getActionIndex();
        if (action == MotionEvent.ACTION_CANCEL) {
            clearTouches();
            return true;
        }
        if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN) {
            float x = (event.getX(index) - ox) / scale, y = (event.getY(index) - oy) / scale;
            if (!pad.contains(x, y)) return action != MotionEvent.ACTION_DOWN;
            for (int i = 0; i < touchIds.length; i++) {
                if (touchIds[i] != -1) continue;
                touchIds[i] = event.getPointerId(index);
                break;
            }
            getParent().requestDisallowInterceptTouchEvent(true);
        }
        for (int i = 0; i < touchIds.length; i++) {
            if (touchIds[i] == -1) continue;
            int pointer = event.findPointerIndex(touchIds[i]);
            if (pointer < 0 || ((action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_POINTER_UP) && pointer == index)) {
                touchIds[i] = -1;
            } else {
                touchX[i] = Math.max(pad.left + 14, Math.min(pad.right - 14, (event.getX(pointer) - ox) / scale));
                touchY[i] = Math.max(pad.top + 14, Math.min(pad.bottom - 14, (event.getY(pointer) - oy) / scale));
            }
        }
        invalidate();
        if (action == MotionEvent.ACTION_UP) performClick();
        return true;
    }

    @Override public boolean performClick() { super.performClick(); return true; }

    private void load(InputStream svg) throws Exception {
        XmlPullParser xml = Xml.newPullParser();
        xml.setInput(svg, "UTF-8");
        Path group = null;
        for (int event = xml.getEventType(); event != XmlPullParser.END_DOCUMENT; event = xml.next()) {
            if (event == XmlPullParser.END_TAG && "g".equals(xml.getName())) group = null;
            if (event != XmlPullParser.START_TAG) continue;
            String tag = xml.getName(), id = xml.getAttributeValue(null, "id");
            if ("g".equals(tag) && id != null) {
                group = new Path();
                art.put(id, group);
                continue;
            }
            Path path = new Path();
            switch (tag) {
                case "path": parse(path, xml.getAttributeValue(null, "d")); break;
                case "circle":
                    path.addCircle(number(xml, "cx"), number(xml, "cy"), number(xml, "r"), Path.Direction.CW);
                    break;
                case "rect":
                    float x = number(xml, "x"), y = number(xml, "y");
                    path.addRect(x, y, x + number(xml, "width"), y + number(xml, "height"), Path.Direction.CW);
                    break;
                default: continue;
            }
            if (id != null) art.put(id, path);
            else if (group != null) group.addPath(path);
            else if (xml.getDepth() == 2) symbols.add(path);
        }
    }

    private static float number(XmlPullParser xml, String name) {
        return Float.parseFloat(xml.getAttributeValue(null, name));
    }

    // The bundled SVG only uses move, relative line, relative cubic and close commands.
    private static void parse(Path path, String data) {
        Matcher tokens = TOKEN.matcher(data);
        char command = 'M';
        float[] values = new float[6];
        int count = 0;
        while (tokens.find()) {
            String token = tokens.group();
            char c = token.charAt(0);
            if (Character.isLetter(c)) {
                command = c;
                if (c == 'Z' || c == 'z') path.close();
                continue;
            }
            values[count++] = Float.parseFloat(token);
            if (count != (command == 'c' ? 6 : 2)) continue;
            switch (command) {
                case 'M': path.moveTo(values[0], values[1]); break;
                case 'm': path.rMoveTo(values[0], values[1]); break;
                case 'l': path.rLineTo(values[0], values[1]); break;
                case 'c': path.rCubicTo(values[0], values[1], values[2], values[3], values[4], values[5]); break;
                default: throw new IllegalArgumentException("Unexpected SVG command: " + command);
            }
            count = 0;
        }
    }
}
