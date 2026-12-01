package dev.hapticbridge.mobile;

import android.view.MotionEvent;
import android.view.View;

final class ControllerTouchpad implements View.OnTouchListener {
    private final View pad;
    private final ControllerReports reports;
    private final boolean tapToClick;
    private final int[] pointers = {-1, -1};
    private final int[] ids = new int[2];
    private int nextId;
    private int generation = -1;
    private boolean gesture;
    private boolean tap;
    private float downX, downY;
    private Runnable releaseClick;

    ControllerTouchpad(View pad, ControllerReports reports, boolean tapToClick) {
        this.pad = pad;
        this.reports = reports;
        this.tapToClick = tapToClick;
    }

    @Override public boolean onTouch(View view, MotionEvent event) {
        int action = event.getActionMasked();
        int current = reports.panelGeneration();
        if (generation != current) {
            generation = current;
            pointers[0] = pointers[1] = -1;
            gesture = tap = false;
            pad.setPressed(false);
        }
        if (action == MotionEvent.ACTION_DOWN) gesture = true;
        if (!gesture) return true;
        if (action == MotionEvent.ACTION_DOWN) {
            tap = tapToClick;
            downX = event.getX();
            downY = event.getY();
        } else if (action == MotionEvent.ACTION_POINTER_DOWN || action == MotionEvent.ACTION_CANCEL) {
            tap = false;
        } else if (tap) {
            float slop = 8 * pad.getResources().getDisplayMetrics().density;
            tap = Math.hypot(event.getX() - downX, event.getY() - downY) < slop;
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
        reports.contacts(contact(event, 0), contact(event, 1), generation);
        if (action == MotionEvent.ACTION_UP && tap && event.getEventTime() - event.getDownTime() <= 200) {
            if (releaseClick != null) pad.removeCallbacks(releaseClick);
            int clickedGeneration = generation;
            releaseClick = () -> reports.tapClick(false, clickedGeneration);
            reports.tapClick(true, clickedGeneration);
            pad.postDelayed(releaseClick, 55);
        }
        pad.setPressed(pointers[0] >= 0 || pointers[1] >= 0);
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
