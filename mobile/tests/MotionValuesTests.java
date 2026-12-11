package dev.hapticbridge.mobile;

public final class MotionValuesTests {
    public static void main(String[] args) {
        testMissingAndReorderedEvents();
        testStableGyroReference();
        short[] stationary = MotionValues.convert(0, 0, 9.80665f, 1, false);
        short[] landscape = MotionValues.convert((float)Math.PI / 2, 0, 0, 1, true);
        short[] reverse = MotionValues.convert((float)Math.PI / 2, 0, 0, 3, true);
        short[] saturated = MotionValues.convert(1000, Float.NaN, -1000, 0, true);
        expect(stationary, 0, 0, 8192);
        expect(landscape, 0, -1440, 0);
        expect(reverse, 0, 1440, 0);
        expect(saturated, 32767, 0, -32768);
        for (boolean sweep : new boolean[]{false, true}) {
            short[] signal = dev.kishilab.diagnostics.TestSignals.calibration(sweep);
            int left = 0, right = 0;
            for (int pair = 0; pair < signal.length; pair += 2) {
                int l = signal[pair], r = signal[pair + 1];
                if (Math.abs(l) > 4000 || Math.abs(r) > 4000 || (l != 0 && r != 0))
                    throw new AssertionError("Calibration waveform exceeded isolation or amplitude bounds.");
                left |= l;
                right |= r;
            }
            if (left == 0 || right == 0) throw new AssertionError("A grip has no calibration signal.");
        }
        StationaryMotion calibration = new StationaryMotion(true, true);
        float[] gravity = {0, 0, 9.80665f}, bias = {.021f, -.012f, .007f}, measured = new float[3];
        long start = 1_000_000_000L;
        for (int i = 0; i <= 85; i++) {
            long at = start + i * 15_000_000L;
            calibration.acceleration(gravity, at);
            boolean accepted = calibration.gyroscope(bias, at);
            if (accepted != (i >= 84)) throw new AssertionError("Incorrect stationary window");
        }
        calibration.applyBias(measured);
        for (int i = 0; i < 3; i++)
            if (Math.abs(measured[i] - bias[i]) > 1e-6f) throw new AssertionError("Incorrect gyro bias");
        calibration.acceleration(new float[]{0, 0, 0}, start + 1_300_000_000L);
        if (calibration.gyroscope(bias, start + 1_300_000_000L))
            throw new AssertionError("Accepted invalid gravity");
        for (int i = 0; i < 120; i++) {
            long at = start + 2_000_000_000L + i * 15_000_000L;
            calibration.acceleration(gravity, at);
            if (calibration.gyroscope(i % 40 == 0 ? new float[]{.2f, 0, 0} : bias, at))
                throw new AssertionError("Accepted motion");
        }
        testIrregularMotion();

        TouchHistory leftHistory = new TouchHistory(), rightHistory = new TouchHistory();
        for (int i = 0; i < 130; i++)
            leftHistory.update(new ControllerReports.Contact(1, i, 0), i);
        rightHistory.update(new ControllerReports.Contact(2, 100, 100), 129);
        if (leftHistory.count() != 96 || leftHistory.x(95) != 129 || rightHistory.count() != 1)
            throw new AssertionError("Contact histories are unbounded or mixed");
        leftHistory.update(null, 130);
        leftHistory.update(new ControllerReports.Contact(1, 150, 1), 131);
        if (leftHistory.count() != 1 || leftHistory.x(0) != 150 || rightHistory.x(0) != 100)
            throw new AssertionError("New gesture was joined to a released contact");
        leftHistory.update(null, 132);
        leftHistory.expire(1000);
        if (leftHistory.count() != 0) throw new AssertionError("Expired trail retained");
        System.out.println("Motion conversion and bounded calibration signals passed.");
    }

    private static void testMissingAndReorderedEvents() {
        StationaryMotion motion = new StationaryMotion(true, true);
        float[] gravity = {0, 0, 9.81f}, still = {.001f, 0, 0};
        long at = 1_000_000_000L;
        for (int i = 0; i < 150; i++, at += 10_000_000L)
            if (motion.gyroscope(still, at)) throw new AssertionError("Missing acceleration accepted");
        for (int i = 0; i < 80; i++, at += 10_000_000L) {
            motion.acceleration(gravity, at);
            motion.gyroscope(still, at);
        }
        at += 250_000_000L;
        for (int i = 0; i <= 125; i++, at += 10_000_000L) {
            motion.acceleration(gravity, at);
            if (i > 0) motion.acceleration(new float[3], at - 5_000_000L);
            if (motion.gyroscope(still, at) != (i == 125))
                throw new AssertionError("Delayed or stale events corrupted the stationary window");
        }
        motion.recordDispatchLag(200_000_000L);
        String result = motion.summary(new float[3]);
        if (!result.contains("OUT_OF_ORDER=125") || !result.contains("max callback lag 200 ms"))
            throw new AssertionError(result);
    }

    private static void testStableGyroReference() {
        float[] gravity = {0, 0, 9.80665f}, bias = {0.001f, 0, 0};
        StationaryMotion motion = new StationaryMotion(true, true);
        long start = 1_000_000_000L;
        for (int i = 0; i <= 125; i++) {
            long at = start + i * 10_000_000L;
            motion.acceleration(gravity, at);
            float[] gyro = i == 0 ? new float[]{.023f, 0, 0} :
                    i == 120 ? new float[]{-.014f, 0, 0} : bias;
            if (motion.gyroscope(gyro, at) != (i == 125))
                throw new AssertionError("A noisy seed prevented a stationary calibration");
            if (motion.gyroscope(new float[]{.2f, 0, 0}, at))
                throw new AssertionError("Accepted a duplicate timestamp");
        }
        float[] measured = new float[3];
        motion.applyBias(measured);
        if (Math.abs(measured[0] - bias[0]) > .0001f)
            throw new AssertionError("Bias moved with the gyro reference");

        motion = new StationaryMotion(true, true);
        for (int i = 0; i <= 125; i++) {
            long at = start + i * 10_000_000L;
            motion.acceleration(gravity, at);
            if (motion.gyroscope(new float[]{i * .0005f, 0, 0}, at))
                throw new AssertionError("Calibration followed a moving gyro reference");
        }
        if (!motion.summary(measured).contains("GYRO_CHANGED=1"))
            throw new AssertionError("The gradual change was not diagnosed");
    }

    private static void testIrregularMotion() {
        float[] bias = {.002f, -.001f, .003f};
        float[] estimated = new float[3];
        float[] gravity = {9.80665f, 0, 0};
        float[] gyro = new float[3];
        long at = 1_000_000_000L;
        StationaryMotion calibration = new StationaryMotion(true, true);
        for (int i = 0; i < 110; i++) {
            at += (9 + i % 7) * 1_000_000L;
            float angle = i * 0.001f;
            calibration.acceleration(new float[]{gravity[0] * (float)Math.cos(angle),
                    gravity[0] * (float)Math.sin(angle), 0}, at);
            if (calibration.gyroscope(new float[]{0, 0, .075f}, at + 1000))
                throw new AssertionError("Accepted a slow tilt through the stationary window");
        }
        String timeout = calibration.summary(estimated);
        if (!timeout.contains("GRAVITY_CHANGED=") || !timeout.contains("rad/s"))
            throw new AssertionError("Missing calibration rejection details");

        for (int attempt = 0; attempt < 3; attempt++) {
            calibration = new StationaryMotion(true, true);
            at += 300_000_000;
            boolean accepted = false;
            for (int i = 0; i < 130 && !accepted; i++) {
                at += (9 + i % 7) * 1_000_000L;
                float noise = i % 2 == 0 ? .0004f : -.0004f;
                gravity[2] = noise;
                calibration.acceleration(gravity, at);
                for (int axis = 0; axis < 3; axis++) gyro[axis] = bias[axis] + noise;
                accepted = calibration.gyroscope(gyro, at + 1000);
                if (attempt == 0 && i == 20) break; // Interrupted attempts never publish a bias.
            }
            if (accepted != (attempt != 0)) throw new AssertionError("Calibration did not recover after interruption");
            if (accepted) calibration.applyBias(estimated);
        }
        for (int axis = 0; axis < 3; axis++)
            if (Math.abs(bias[axis] - estimated[axis]) > .00002f) throw new AssertionError("Unstable bias estimate");
        short[] small = MotionValues.convert(bias[0] + .004f - estimated[0], bias[1] - estimated[1],
                bias[2] - estimated[2], 1, true);
        expect(small, 0, -4, 0);
        expect(MotionValues.convert(9.80665f, 0, 0, 1, false), 0, -8192, 0);
        expect(MotionValues.convert(9.80665f, 0, 0, 2, false), -8192, 0, 0);
        expect(MotionValues.convert(9.80665f, 0, 0, 3, false), 0, 8192, 0);
    }

    private static void expect(short[] axes, int x, int y, int z) {
        if (axes[0] != x || axes[1] != y || axes[2] != z)
            throw new AssertionError(java.util.Arrays.toString(axes));
    }
}
