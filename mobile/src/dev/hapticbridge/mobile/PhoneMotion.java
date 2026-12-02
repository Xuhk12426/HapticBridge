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
    private final float[] bias = new float[3];
    private final android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());
    private StationaryMotion calibration;
    private java.util.function.Consumer<Boolean> completion;
    private final Runnable timeout = () -> finishCalibration(false);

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
        main.removeCallbacks(timeout);
        calibration = null;
        completion = null;
        manager.unregisterListener(this);
        gyroActive = accelActive = false;
        gyro = accel = zero;
        lastSent = lastGyro = lastAccel = 0;
        reports.motion(zero, zero);
    }

    void clearBias() { java.util.Arrays.fill(bias, 0); }

    void calibrate(boolean gyroEnabled, boolean accelEnabled, java.util.function.Consumer<Boolean> done) {
        start(gyroEnabled, accelEnabled || gyroEnabled, 0);
        if (!gyroActive && !accelActive) { done.accept(true); return; }
        calibration = new StationaryMotion(gyroActive, accelActive);
        completion = done;
        main.postDelayed(timeout, 3500);
    }

    private void finishCalibration(boolean valid) {
        if (calibration == null) return;
        if (valid) calibration.applyBias(bias);
        java.util.function.Consumer<Boolean> done = completion;
        stop();
        done.accept(valid);
    }

    @Override public void onSensorChanged(SensorEvent event) {
        float[] values = event.values;
        if (calibration != null) {
            boolean accepted = event.sensor == gyroSensor
                    ? calibration.gyroscope(values, event.timestamp)
                    : calibration.acceleration(values, event.timestamp);
            if (accepted) finishCalibration(true);
            return;
        }
        if (event.sensor.getType() == Sensor.TYPE_GYROSCOPE && gyroActive) {
            if (event.timestamp <= lastGyro) return;
            lastGyro = event.timestamp;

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
