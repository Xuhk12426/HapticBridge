package dev.hapticbridge.mobile;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.view.View;

/** Native diagram. Screen and grip lights reflect actual link and USB state. */
final class GripMap extends View {
    private final Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path shell = new Path();
    private final int accent;
    private boolean link, usb, ready;

    GripMap(Context context, int accent) {
        super(context);
        this.accent = accent;
        shell.moveTo(64,13);
        shell.lineTo(44,13);
        shell.cubicTo(16,13,8,32,8,66);
        shell.lineTo(10,87);
        shell.cubicTo(12,106,30,107,38,97);
        shell.lineTo(46,87);
        shell.lineTo(64,87);
        shell.close();
        setContentDescription("Open controller and connection details");
        setFocusable(true);
    }

    void state(boolean linked, boolean granted, boolean complete) {
        if (link == linked && usb == granted && ready == complete) return;
        link = linked;
        usb = granted;
        ready = complete;
        invalidate();
    }

    private void fill(int color) { pen.setStyle(Paint.Style.FILL); pen.setColor(color); }
    private void line(int color, float width) {
        pen.setStyle(Paint.Style.STROKE);
        pen.setStrokeWidth(width);
        pen.setColor(color);
    }

    @Override protected void onDraw(Canvas c) {
        float scale = Math.min(getWidth()/300f, getHeight()/110f);
        c.save();
        c.translate((getWidth()-300*scale)/2, (getHeight()-110*scale)/2);
        c.scale(scale, scale);
        fill(0xff080e14);
        c.drawRoundRect(55,8,245,94,12,12,pen);
        line(link ? accent : 0xff506470,1.5f);
        c.drawRoundRect(58,10,242,92,10,10,pen);
        for (int i=-12;i<=12;i++) {
            float height = i == 0 ? 23 : 2 + (float)(Math.pow(Math.cos(i*.58),2)*(21-Math.abs(i)*1.5));
            fill(ready ? accent : link ? 0xff94cad9 : 0xff455765);
            c.drawRoundRect(148+i*5,51-height,151+i*5,51+height,2,2,pen);
        }
        for (int side=0; side<2; side++) {
            c.save();
            if (side == 1) { c.translate(300,0); c.scale(-1,1); }
            fill(0xff566674);
            c.drawRoundRect(30,9,56,18,4,4,pen);
            fill(0xff293844);
            c.drawPath(shell,pen);
            line(usb ? accent : 0xff748591,1.35f);
            c.drawPath(shell,pen);
            fill(usb ? accent : 0xff6e838f);
            c.drawRoundRect(58,35,60,63,1,1,pen);
            int x = side == 0 ? 30 : 41, y = side == 0 ? 38 : 69;
            fill(0xff101923); c.drawCircle(x,y,13,pen);
            line(0xff9aaeb7,1); c.drawCircle(x,y,10,pen);
            fill(0xff435460); c.drawCircle(x,y,8,pen);
            if (side == 0) {
                fill(0xffb0c3cd);
                c.drawRoundRect(31,66,51,72,1,1,pen);
                c.drawRoundRect(38,59,44,79,1,1,pen);
            } else {
                fill(usb ? accent : 0xffc4d1db);
                c.drawCircle(30,30,3.8f,pen); c.drawCircle(30,47,3.8f,pen);
                c.drawCircle(21.5f,38.5f,3.8f,pen); c.drawCircle(38.5f,38.5f,3.8f,pen);
            }
            c.restore();
        }
        c.restore();
    }
}
