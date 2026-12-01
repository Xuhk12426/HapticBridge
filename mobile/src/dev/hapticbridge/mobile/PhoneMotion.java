package dev.hapticbridge.mobile;

import android.content.Context;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;

final class PhoneMotion implements SensorEventListener {
    private final SensorManager manager;
    private final Sensor gyroSensor, accelSensor;
    private final ControllerReports reports;
    private final short[] zero = new short[3];
    private short[] gyro, accel;
    private long lastSent, lastGyro, lastAccel;
    private int rotation;
    private boolean gyroActive, accelActive;
    private final float[] bias = new float[3], zeroSum = new float[3];
    private int zeroCount;
    private boolean zeroRequested;

    PhoneMotion(Context context, ControllerReports reports) {
        manager = (SensorManager)context.getSystemService(Context.SENSOR_SERVICE);
        gyroSensor = manager.getDefaultSensor(Sensor.TYPE_GYROSCOPE);
        accelSensor = manager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        this.reports = reports;
    }

    boolean hasGyroscope() { return gyroSensor != null; }
    boolean hasAccelerometer() { return accelSensor != null; }

    void start(boolean gyroscope, boolean accelerometer, int displayRotation) {
        stop();
        rotation = displayRotation;
        gyroActive = gyroscope && gyroSensor != null && manager.registerListener(this, gyroSensor, 15000);
        accelActive = accelerometer && accelSensor != null && manager.registerListener(this, accelSensor, 15000);
    }

    void stop() {
        manager.unregisterListener(this);
        gyroActive = accelActive = false;
        gyro = accel = zero;
        lastSent = lastGyro = lastAccel = 0;
        reports.motion(zero, zero);
    }

    void requestZero() {
        java.util.Arrays.fill(zeroSum, 0);
        zeroCount = 0;
        zeroRequested = true;
    }

    @Override public void onSensorChanged(SensorEvent event) {
        float[] values = event.values;
        if (event.sensor.getType() == Sensor.TYPE_GYROSCOPE && gyroActive) {
            if (event.timestamp <= lastGyro) return;
            lastGyro = event.timestamp;
            if (zeroRequested) {
                if (!Float.isFinite(values[0]) || !Float.isFinite(values[1]) || !Float.isFinite(values[2]) ||
                        Math.abs(values[0]) > 0.2f || Math.abs(values[1]) > 0.2f || Math.abs(values[2]) > 0.2f)
                    requestZero();
                else {
                    for (int i = 0; i < 3; i++) zeroSum[i] += values[i];
                    if (++zeroCount == 30) {
                        for (int i = 0; i < 3; i++) bias[i] = zeroSum[i] / zeroCount;
                        zeroRequested = false;
                    }
                }
            }
            gyro = MotionValues.convert(values[0] - bias[0], values[1] - bias[1], values[2] - bias[2], rotation, true);
        } else if (event.sensor.getType() == Sensor.TYPE_ACCELEROMETER && accelActive) {
            if (event.timestamp <= lastAccel) return;
            lastAccel = event.timestamp;
            accel = MotionValues.convert(values[0], values[1], values[2], rotation, false);
        } else return;
        if (event.timestamp - lastSent >= 16_000_000) {
            lastSent = event.timestamp;
            reports.motion(gyro, accel);
        }
    }

    @Override public void onAccuracyChanged(Sensor sensor, int accuracy) { }
}
