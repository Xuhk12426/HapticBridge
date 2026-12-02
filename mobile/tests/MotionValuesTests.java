package dev.hapticbridge.mobile;

public final class MotionValuesTests {
    public static void main(String[] args) {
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

    private static void expect(short[] axes, int x, int y, int z) {
        if (axes[0] != x || axes[1] != y || axes[2] != z)
            throw new AssertionError(java.util.Arrays.toString(axes));
    }
}
