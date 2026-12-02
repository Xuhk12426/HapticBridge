package dev.hapticbridge.mobile;

/** Estimates residual zero-rate offset from the platform's calibrated sensors. */
final class StationaryMotion {
    private static final long REQUIRED = 1_250_000_000L;
    private static final long MAX_GAP = 100_000_000L;
    private final boolean gyro, accel;
    private final float[] gravity = new float[3], reference = new float[3], sum = new float[3], firstGyro = new float[3];
    private long lastAccel, start, lastSample;
    private int count;

    StationaryMotion(boolean gyro, boolean accel) {
        this.gyro = gyro;
        this.accel = accel;
    }

    boolean acceleration(float[] values, long at) {
        System.arraycopy(values, 0, gravity, 0, 3);
        lastAccel = at;
        if (Math.abs(length(values) - 9.80665) > 0.45 || !Double.isFinite(length(values))
                || (start != 0 && distance(values, reference) > 0.35)) reset();
        return !gyro && sample(null, at);
    }

    boolean gyroscope(float[] values, long at) {
        double speed = length(values);
        if (!Double.isFinite(speed) || speed > 0.08 || (start != 0 && distance(values, firstGyro) > 0.035)) {
            reset();
            return false;
        }
        return sample(values, at);
    }

    private boolean sample(float[] values, long at) {
        if (accel && (lastAccel == 0 || Math.abs(at - lastAccel) > MAX_GAP
                || !Double.isFinite(length(gravity)) || Math.abs(length(gravity) - 9.80665) > 0.45)) {
            reset();
            return false;
        }
        if (lastSample != 0 && (at <= lastSample || at - lastSample > MAX_GAP)) reset();
        if (start == 0) {
            start = at;
            System.arraycopy(gravity, 0, reference, 0, 3);
            if (values != null) System.arraycopy(values, 0, firstGyro, 0, 3);
        }
        lastSample = at;
        count++;
        if (values != null) for (int i = 0; i < 3; i++) sum[i] += values[i];
        return at - start >= REQUIRED && count >= 25;
    }

    void applyBias(float[] output) {
        if (gyro && count != 0) for (int i = 0; i < 3; i++) output[i] = sum[i] / count;
    }

    private void reset() {
        start = lastSample = 0;
        count = 0;
        java.util.Arrays.fill(sum, 0);
    }

    private static double length(float[] a) { return Math.hypot(Math.hypot(a[0], a[1]), a[2]); }
    private static double distance(float[] a, float[] b) {
        return Math.hypot(Math.hypot(a[0] - b[0], a[1] - b[1]), a[2] - b[2]);
    }
}
