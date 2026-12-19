package dev.hapticbridge.mobile;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.drawable.Drawable;

/** Original 24-unit line icons used in HapticBridge Mobile. */
final class UiIcon extends Drawable {
    enum Kind { PC, CONTROLLER, STREAMING, WAVE, AUDIO, USB, CHEVRON, LOCK, CHECK, WAIT, ERROR, MINUS }
    private final Kind kind;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();

    UiIcon(Kind kind, int color, int size) {
        this.kind = kind;
        paint.setColor(color);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(1.8f);
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setStrokeJoin(Paint.Join.ROUND);
        setBounds(0, 0, size, size);
    }

    @Override public void draw(Canvas canvas) {
        canvas.save();
        canvas.translate(getBounds().left, getBounds().top);
        canvas.scale(getBounds().width() / 24f, getBounds().height() / 24f);
        switch (kind) {
            case PC:
            case STREAMING:
                canvas.drawRoundRect(2, 3, 22, 17, 2, 2, paint);
                line(canvas, 8, 21, 16, 21);
                line(canvas, 12, 17, 12, 21);
                if (kind == Kind.STREAMING) line(canvas, 10, 7, 15, 10, 10, 13, 10, 7);
                break;
            case CONTROLLER:
                path.reset();
                path.moveTo(7, 7);
                path.cubicTo(3, 7, 3, 10, 2, 15);
                path.cubicTo(1, 20, 5, 21, 8, 17);
                path.lineTo(16, 17);
                path.cubicTo(19, 21, 23, 20, 22, 15);
                path.cubicTo(21, 10, 21, 7, 17, 7);
                path.close();
                canvas.drawPath(path, paint);
                line(canvas, 5, 12, 10, 12);
                line(canvas, 7.5f, 9.5f, 7.5f, 14.5f);
                canvas.drawCircle(16, 11, .6f, paint);
                canvas.drawCircle(19, 13, .6f, paint);
                break;
            case WAVE: line(canvas, 2, 12, 6, 12, 9, 5, 13, 19, 16, 10, 18, 12, 22, 12); break;
            case AUDIO:
                line(canvas, 3, 9, 7, 9, 12, 5, 12, 19, 7, 15, 3, 15, 3, 9);
                canvas.drawArc(10, 7, 20, 17, -55, 110, false, paint);
                canvas.drawArc(8, 4, 23, 20, -55, 110, false, paint);
                break;
            case USB:
                line(canvas, 12, 21, 12, 3, 9, 6);
                line(canvas, 12, 3, 15, 6);
                line(canvas, 12, 16, 6, 12, 6, 9);
                line(canvas, 12, 13, 18, 9, 18, 7);
                break;
            case CHEVRON: line(canvas, 9, 5, 16, 12, 9, 19); break;
            case LOCK:
                canvas.drawRoundRect(5, 10, 19, 21, 2, 2, paint);
                canvas.drawArc(8, 3, 16, 13, 180, 180, false, paint);
                line(canvas, 8, 8, 8, 10);
                line(canvas, 16, 8, 16, 10);
                line(canvas, 12, 14, 12, 17);
                break;
            case CHECK: line(canvas, 4, 12, 9, 17, 20, 6); break;
            case WAIT: canvas.drawCircle(12, 12, 6, paint); break;
            case ERROR:
                canvas.drawCircle(12, 12, 9, paint);
                line(canvas, 12, 7, 12, 12);
                canvas.drawCircle(12, 16, .5f, paint);
                break;
            case MINUS: line(canvas, 6, 12, 18, 12); break;
        }
        canvas.restore();
    }

    private void line(Canvas canvas, float... points) {
        path.reset();
        path.moveTo(points[0], points[1]);
        for (int i = 2; i < points.length; i += 2) path.lineTo(points[i], points[i + 1]);
        canvas.drawPath(path, paint);
    }

    @Override public void setAlpha(int alpha) { paint.setAlpha(alpha); }
    @Override public void setColorFilter(ColorFilter filter) { paint.setColorFilter(filter); }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}
