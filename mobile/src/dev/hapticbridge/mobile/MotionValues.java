package dev.hapticbridge.mobile;

final class MotionValues {
    static short[] convert(float x, float y, float z, int rotation, boolean gyro) {
        // Android display rotation uses the values 0 through 3. The V5 relay accepts the
        // same raw counts as the existing DS4 path: 16 per degree/s and 8192 per g.
        float screenX = rotation == 1 ? y : rotation == 2 ? -x : rotation == 3 ? -y : x;
        float screenY = rotation == 1 ? -x : rotation == 2 ? -y : rotation == 3 ? x : y;
        double scale = gyro ? 16 * 180 / Math.PI : 8192 / 9.80665;
        return new short[]{counts(screenX, scale), counts(screenY, scale), counts(z, scale)};
    }

    private static short counts(float value, double scale) {
        if (!Float.isFinite(value)) return 0;
        return (short)Math.max(Short.MIN_VALUE, Math.min(Short.MAX_VALUE, Math.round(value * scale)));
    }
}
