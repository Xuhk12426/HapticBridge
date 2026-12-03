package dev.hapticbridge.mobile;

/** Estimates residual zero-rate offset from the platform's calibrated sensors. */
final class StationaryMotion {
    private static final long REQUIRED = 1_250_000_000L;
    private static final long MAX_GAP = 100_000_000L;
    private static final int GYRO_REFERENCE_SAMPLES = 5;
    private static final double MAX_GYRO_CHANGE = 0.035;
    private final boolean gyro, accel;
    private final float[] gravity = new float[3], reference = new float[3], sum = new float[3], gyroReference = new float[3];
    private long lastAccel, lastGyro, start, lastSample;
    private long maxDispatchLag = -1;
    private int count, bestCount;
    private long bestSpan;
    private double maxGyroChange;
    private final Samples gyroSamples = new Samples(), accelSamples = new Samples();
    private enum Rejection { GRAVITY_MAGNITUDE, GRAVITY_CHANGED, GYRO_SPEED, GYRO_CHANGED, ACCEL_STALE, TIMESTAMP_GAP, OUT_OF_ORDER }
    private final int[] rejected = new int[Rejection.values().length];
    private boolean gravityValid;

    StationaryMotion(boolean gyro, boolean accel) {
        this.gyro = gyro;
        this.accel = accel;
    }

    boolean acceleration(float[] values, long at) {
        if (at <= lastAccel) {
            rejected[Rejection.OUT_OF_ORDER.ordinal()]++;
            return false;
        }
        if (lastAccel != 0 && at - lastAccel > MAX_GAP) reset(Rejection.TIMESTAMP_GAP);
        accelSamples.add(values, at);
        System.arraycopy(values, 0, gravity, 0, 3);
        lastAccel = at;
        double magnitude = length(values);
        gravityValid = Double.isFinite(magnitude) && Math.abs(magnitude - 9.80665) <= 0.45;
        if (!gravityValid) {
            reset(Rejection.GRAVITY_MAGNITUDE);
            return false;
        }
        if (start != 0 && distance(values, reference) > 0.35) reset(Rejection.GRAVITY_CHANGED);
        return !gyro && sample(null, at);
    }

    boolean gyroscope(float[] values, long at) {
        if (at <= lastGyro) {
            rejected[Rejection.OUT_OF_ORDER.ordinal()]++;
            return false;
        }
        lastGyro = at;
        gyroSamples.add(values, at);
        double speed = length(values);
        if (!Double.isFinite(speed) || speed > 0.08) {
            reset(Rejection.GYRO_SPEED);
            return false;
        }
        if (start != 0 && at - lastSample <= MAX_GAP) {
            double change = distance(values, gyroReference);
            maxGyroChange = Math.max(maxGyroChange, change);
            if (change > MAX_GYRO_CHANGE) {
                reset(Rejection.GYRO_CHANGED);
                return false;
            }
        }
        return sample(values, at);
    }

    private boolean sample(float[] values, long at) {
        if (accel && (lastAccel == 0 || Math.abs(at - lastAccel) > MAX_GAP || !gravityValid)) {
            reset(gravityValid || lastAccel == 0 ? Rejection.ACCEL_STALE : Rejection.GRAVITY_MAGNITUDE);
            return false;
        }
        if (lastSample != 0 && (at <= lastSample || at - lastSample > MAX_GAP)) reset(Rejection.TIMESTAMP_GAP);
        if (start == 0) {
            start = at;
            System.arraycopy(gravity, 0, reference, 0, 3);
            if (values != null) System.arraycopy(values, 0, gyroReference, 0, 3);
        }
        lastSample = at;
        count++;
        long span = at - start;
        if (span > bestSpan || (span == bestSpan && count > bestCount)) {
            bestSpan = span;
            bestCount = count;
        }
        if (values != null) {
            for (int i = 0; i < 3; i++) sum[i] += values[i];
            // Freeze the mean of the first mutually stable samples. One noisy
            // reading should not anchor the entire window, and a moving mean
            // would let gradual motion move the reference throughout the test.
            if (count == GYRO_REFERENCE_SAMPLES)
                for (int i = 0; i < 3; i++) gyroReference[i] = sum[i] / count;
        }
        return span >= REQUIRED && count >= 25;
    }

    void applyBias(float[] output) {
        if (gyro && count != 0) for (int i = 0; i < 3; i++) output[i] = sum[i] / count;
    }

    void recordDispatchLag(long lag) { maxDispatchLag = Math.max(maxDispatchLag, lag); }

    String summary(float[] bias) {
        StringBuilder reasons = new StringBuilder();
        for (Rejection reason : Rejection.values()) {
            int occurrences = rejected[reason.ordinal()];
            if (occurrences != 0) reasons.append(' ').append(reason.name()).append('=').append(occurrences);
        }
        return "best stationary window " + bestCount + "/25 samples, " + bestSpan / 1_000_000 +
                "/1250 ms, max callback lag " + (maxDispatchLag < 0 ? "unavailable" : maxDispatchLag / 1_000_000 + " ms") +
                "\nRejections" +
                (reasons.length() == 0 ? " none" : reasons) +
                "\nMaximum in-window gyro reference deviation (rad/s) " +
                String.format(java.util.Locale.ROOT, "%.6f", maxGyroChange) +
                "\nAndroid gyroscope (rad/s) " + gyroSamples.summary() +
                "\nGyroscope bias (rad/s) " + vector(bias[0], bias[1], bias[2]) +
                "\nCorrected mean gyroscope (rad/s) " + (gyroSamples.count == 0 ? "unavailable" :
                        vector(gyroSamples.mean(0) - bias[0], gyroSamples.mean(1) - bias[1], gyroSamples.mean(2) - bias[2])) +
                "\nAndroid accelerometer with gravity (m/s²) " + accelSamples.summary();
    }

    private void reset(Rejection reason) {
        rejected[reason.ordinal()]++;
        start = lastSample = 0;
        count = 0;
        java.util.Arrays.fill(sum, 0);
    }

    private static String vector(double x, double y, double z) {
        return String.format(java.util.Locale.ROOT, "(%+.6f, %+.6f, %+.6f)", x, y, z);
    }

    private static final class Samples {
        private final double[] sum = new double[3], squares = new double[3];
        private long first, last, maxGap;
        private int count;

        void add(float[] values, long at) {
            if (at <= last || !Float.isFinite(values[0]) || !Float.isFinite(values[1]) ||
                    !Float.isFinite(values[2])) return;
            if (count++ == 0) first = at;
            else maxGap = Math.max(maxGap, at - last);
            last = at;
            for (int i = 0; i < 3; i++) {
                sum[i] += values[i];
                squares[i] += (double)values[i] * values[i];
            }
        }

        double mean(int axis) { return sum[axis] / count; }

        double deviation(int axis) {
            return Math.sqrt(Math.max(0, squares[axis] / count - mean(axis) * mean(axis)));
        }

        String summary() {
            if (count == 0) return "no samples";
            return String.format(java.util.Locale.ROOT, "%d samples at %.1f Hz, longest gap %.1f ms, mean %s, SD %s",
                    count, last > first ? (count - 1) * 1e9 / (last - first) : 0, maxGap / 1e6,
                    vector(mean(0), mean(1), mean(2)), vector(deviation(0), deviation(1), deviation(2)));
        }
    }

    private static double length(float[] a) { return Math.hypot(Math.hypot(a[0], a[1]), a[2]); }
    private static double distance(float[] a, float[] b) {
        return Math.hypot(Math.hypot(a[0] - b[0], a[1] - b[1]), a[2] - b[2]);
    }
}
