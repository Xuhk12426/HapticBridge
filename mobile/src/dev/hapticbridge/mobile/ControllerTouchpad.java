package dev.hapticbridge.mobile;

import android.view.MotionEvent;
import android.view.View;
import dev.kishilab.diagnostics.LiveLatency;

final class ControllerTouchpad implements View.OnTouchListener {
    private final TouchFeedbackView pad;
    private final ControllerReports reports;
    private final boolean tapToClick;
    private final int[] pointers = {-1, -1};
    private final int[] ids = new int[2];
    private int nextId;
    private int generation = -1;
    private boolean gesture;
    private final TapGesture tap = new TapGesture();
    private Runnable releaseClick;

    ControllerTouchpad(TouchFeedbackView pad, ControllerReports reports, boolean tapToClick) {
        this.pad = pad;
        this.reports = reports;
        this.tapToClick = tapToClick;
    }

    @Override public boolean onTouch(View view, MotionEvent event) {
        long callback = LiveLatency.INSTANCE.enabled(LiveLatency.INPUT) ? System.nanoTime() : 0;
        long age = callback == 0 ? -1 : (android.os.SystemClock.uptimeMillis() - event.getEventTime()) * 1_000_000L;
        int action = event.getActionMasked();
        int current = reports.panelGeneration();
        if (generation != current) {
            generation = current;
            pointers[0] = pointers[1] = -1;
            gesture = false;
            tap.cancel();
            pad.clear();
        }
        if (action == MotionEvent.ACTION_DOWN) gesture = true;
        if (!gesture) return true;
        boolean click = false;
        if (action == MotionEvent.ACTION_DOWN) {
            tap.down(event.getX(), event.getY(), event.getEventTime(),
                    android.view.ViewConfiguration.get(pad.getContext()).getScaledTouchSlop(), tapToClick);
        } else if (action == MotionEvent.ACTION_POINTER_DOWN || action == MotionEvent.ACTION_CANCEL) {
            tap.cancel();
        } else {
            for (int i = 0; i < event.getHistorySize(); i++)
                tap.move(event.getHistoricalX(0, i), event.getHistoricalY(0, i));
            if (action == MotionEvent.ACTION_UP)
                click = tap.up(event.getX(), event.getY(), event.getEventTime());
            else tap.move(event.getX(), event.getY());
        }
        // Send the click while the finger is still down, then release the contact normally.
        if (click) {
            if (releaseClick != null) pad.removeCallbacks(releaseClick);
            int clickedGeneration = generation;
            releaseClick = () -> reports.tapClick(false, clickedGeneration);
            reports.tapClick(true, clickedGeneration);
            pad.flashClick();
            pad.postDelayed(releaseClick, 55);
        }
        if (action == MotionEvent.ACTION_CANCEL || action == MotionEvent.ACTION_UP) {
            pointers[0] = pointers[1] = -1;
            gesture = false;
        } else if (action == MotionEvent.ACTION_POINTER_UP) {
            int pointer = event.getPointerId(event.getActionIndex());
            for (int i = 0; i < pointers.length; i++) if (pointers[i] == pointer) pointers[i] = -1;
        } else if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN) {
            for (int i = 0; i < pointers.length; i++) {
                if (pointers[i] != -1) continue;
                pointers[i] = event.getPointerId(event.getActionIndex());
                int id = nextId++ & 127;
                if (pointers[1 - i] >= 0 && id == ids[1 - i]) id = nextId++ & 127;
                ids[i] = id;
                break;
            }
        }
        ControllerReports.Contact first = contact(event, 0), second = contact(event, 1);
        reports.contacts(first, second, generation, callback, age);
        pad.contacts(first, second);

        return true;
    }

    private ControllerReports.Contact contact(MotionEvent event, int slot) {
        if (pointers[slot] < 0) return null;
        int index = event.findPointerIndex(pointers[slot]);
        if (index < 0) return null;
        return new ControllerReports.Contact(ids[slot],
                normalize(event.getX(index), pad.getWidth(), 1919),
                normalize(event.getY(index), pad.getHeight(), 1079));
    }

    private static int normalize(float position, int size, int max) {
        return Math.min(max, Math.max(0, Math.round(position * max / Math.max(1, size - 1))));
    }
}
