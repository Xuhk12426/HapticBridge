package dev.hapticbridge.mobile;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.os.SystemClock;
import android.view.View;

/** Canvas-only feedback. Transport coordinates and rate remain owned by ControllerTouchpad. */
final class TouchFeedbackView extends View {
    private static final long RIPPLE = 240;
    private final TouchHistory[] tracks = {new TouchHistory(), new TouchHistory()};
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final int accent;
    private final int[] colors;
    private final float density;
    private long clickUntil;
    private boolean clickHeld;

    TouchFeedbackView(Context context, int accent) {
        super(context);
        this.accent = accent;
        colors = new int[] {accent, 0xff48b9a8};
        density = getResources().getDisplayMetrics().density;
        paint.setStrokeCap(Paint.Cap.ROUND);
    }

    void contacts(ControllerReports.Contact first, ControllerReports.Contact second) {
        long now = SystemClock.uptimeMillis();
        tracks[0].update(first, now);
        tracks[1].update(second, now);
        invalidate();
    }

    void flashClick() { clickUntil = SystemClock.uptimeMillis() + 150; invalidate(); }
    void setClickHeld(boolean held) { clickHeld = held; if (held) flashClick(); else invalidate(); }

    void clear() {
        for (TouchHistory track : tracks) track.clear();
        clickHeld = false;
        clickUntil = 0;
        invalidate();
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (!focused) clear();
    }

    @Override protected void onDetachedFromWindow() { clear(); super.onDetachedFromWindow(); }

    @Override protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(accent);
        paint.setAlpha(48);
        float pitch = 18 * density;
        for (float x = getWidth()/2f % pitch; x < getWidth(); x += pitch)
            for (float y = getHeight()/2f % pitch; y < getHeight(); y += pitch)
                canvas.drawCircle(x,y,density,paint);
        paint.setAlpha(255);
        long now = SystemClock.uptimeMillis();
        boolean animate = now < clickUntil;
        if (animate || clickHeld) {
            stroke(accent, 230, 2.5f);
            float inset = 2 * density, corner = 10 * density;
            canvas.drawRoundRect(inset, inset, getWidth() - inset, getHeight() - inset, corner, corner, paint);
        }
        for (int finger = 0; finger < tracks.length; finger++) {
            TouchHistory track = tracks[finger];
            track.expire(now);
            int count = track.count(), color = colors[finger];
            for (int i = 1; i < count; i++) {
                float fade = Math.max(0, 1f - (now - track.at(i)) / (float)TouchHistory.LIFETIME);
                if (fade == 0) continue;
                stroke(color, (int)(fade * 220), 1 + 2 * fade);
                canvas.drawLine(x(track, i - 1), y(track, i - 1), x(track, i), y(track, i), paint);
                animate = true;
            }
            if (!track.active() || count == 0) continue;
            float x = x(track, count - 1), y = y(track, count - 1);
            long age = now - track.down();
            if (age < RIPPLE) {
                float fraction = age / (float)RIPPLE;
                stroke(color, (int)(190 * (1 - fraction)), 1.6f);
                canvas.drawCircle(x(track.downX()), y(track.downY()), (7 + 18 * fraction) * density, paint);
                animate = true;
            }
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(color);
            paint.setAlpha(40);
            canvas.drawCircle(x, y, 11 * density, paint);
            paint.setAlpha(255);
            canvas.drawCircle(x, y, 4.5f * density, paint);
        }
        if (animate) postInvalidateOnAnimation();
    }

    private void stroke(int color, int alpha, float width) {
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(width * density);
        paint.setColor(color);
        paint.setAlpha(alpha);
    }

    private float x(TouchHistory track, int i) { return x(track.x(i)); }
    private float y(TouchHistory track, int i) { return y(track.y(i)); }
    private float x(int code) { return code * (getWidth() - 1) / 1919f; }
    private float y(int code) { return code * (getHeight() - 1) / 1079f; }
}
