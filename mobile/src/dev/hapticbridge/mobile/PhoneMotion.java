package dev.hapticbridge.mobile;

import android.content.Context;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;

final class PhoneMotion implements SensorEventListener {
    // Sensor ownership is confined to the main looper, including callbacks.
    private static PhoneMotion owner;
    private final SensorManager manager;
    private final Sensor gyroSensor, accelSensor;
    private final ControllerReports reports;
    private final short[] zero = new short[3];
    private short[] gyro, accel;
    private long lastSent, lastGyro, lastAccel;
    private int rotation;
    private boolean gyroActive, accelActive;
    private final float[] bias = new float[3];
    private int calibrationEpoch;
    private long registrationTime;
    private final android.os.Handler main = new android.os.Handler(android.os.Looper.getMainLooper());
    private StationaryMotion calibration;
    private java.util.function.Consumer<Boolean> completion;
    private final Runnable timeout = () -> finishCalibration(false);
    private ControllerReports.MotionDelivery delivery;
    private java.util.function.Consumer<String> deliveryComplete;
    private final Runnable deliveryTimeout = this::finishMotionDelivery;
    private String lastValid = "";
    private String result = "No calibration recorded.";

    PhoneMotion(Context context, ControllerReports reports) {
        manager = (SensorManager)context.getSystemService(Context.SENSOR_SERVICE);
        gyroSensor = manager.getDefaultSensor(Sensor.TYPE_GYROSCOPE);
        accelSensor = manager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        this.reports = reports;
    }

    boolean hasGyroscope() { return gyroSensor != null; }
    boolean hasAccelerometer() { return accelSensor != null; }
    String calibrationResult() { return result; }
    String lastValidCalibration() { return lastValid; }
    boolean isCalibrating() { return calibration != null; }
    boolean isSampling() { return gyroActive || accelActive; }

    String localReading() {
        if (calibration != null) {
            return "Gyroscope: " + sensorReading(gyroSensor, gyroActive) +
                    "\nAccelerometer: " + sensorReading(accelSensor, accelActive);
        }
        String degrees = gyroActive && lastGyro > 0 ? String.format(java.util.Locale.ROOT,
                "%+.1f  %+.1f  %+.1f", gyro[0] / 16f, gyro[1] / 16f, gyro[2] / 16f) : sensorReading(gyroSensor, gyroActive);
        String acceleration = accelActive && lastAccel > 0 ? String.format(java.util.Locale.ROOT,
                "%+.2f  %+.2f  %+.2f", accel[0] / 8192f, accel[1] / 8192f, accel[2] / 8192f) : sensorReading(accelSensor, accelActive);
        String tilt = accelActive && lastAccel > 0 ? String.format(java.util.Locale.ROOT,
                "  ·  Tilt %.0f°", Math.toDegrees(Math.atan2(Math.hypot(accel[0], accel[1]), accel[2]))) : "";
        return "Phone motion · X / Y / Z\nGyro °/s  " + degrees + "\nAccel g  " + acceleration + tilt;
    }

    private String sensorReading(Sensor sensor, boolean active) {
        if (sensor == null) return "Sensor unavailable";
        if (!active) return calibration == null ? "Sensor inactive" : "Sensor unavailable for calibration";
        return calibration == null ? "Waiting for sensor samples" : "Measuring stationary motion";
    }

    void start(boolean gyroscope, boolean accelerometer, int displayRotation) {
        if (owner != null && owner != this) owner.stop();
        stop();
        owner = this;
        registrationTime = android.os.SystemClock.elapsedRealtimeNanos();
        calibrationEpoch = reports.readMotionCalibration(bias);
        rotation = displayRotation;
        gyroActive = gyroscope && gyroSensor != null && manager.registerListener(this, gyroSensor, 15000);
        accelActive = accelerometer && accelSensor != null && manager.registerListener(this, accelSensor, 15000);
    }

    void stop() {
        main.removeCallbacks(timeout);
        finishMotionDelivery();
        if (calibration != null) result = "Calibration interrupted. " + calibration.summary(bias);
        calibration = null;
        completion = null;
        manager.unregisterListener(this);
        gyroActive = accelActive = false;
        gyro = accel = zero;
        lastSent = lastGyro = lastAccel = 0;
        if (owner == this) {
            owner = null;
            reports.motion(zero, zero);
        }
    }

    void clearBias() {
        reports.resetMotionCalibration();
        calibrationEpoch = reports.readMotionCalibration(bias);
    }

    void recordMotionDelivery(java.util.function.Consumer<String> done) {
        finishMotionDelivery();
        delivery = reports.beginMotionDelivery();
        deliveryComplete = done;
        main.postDelayed(deliveryTimeout, 3000);
    }

    private void finishMotionDelivery() {
        if (delivery == null) return;
        main.removeCallbacks(deliveryTimeout);
        reports.endMotionDelivery(delivery);
        String summary = delivery.summary();
        delivery = null;
        java.util.function.Consumer<String> done = deliveryComplete;
        deliveryComplete = null;
        done.accept(summary);
    }

    void calibrate(boolean gyroEnabled, boolean accelEnabled, java.util.function.Consumer<Boolean> done) {
        boolean requireAccel = accelEnabled || (gyroEnabled && hasAccelerometer());
        start(gyroEnabled, requireAccel, 0);
        if ((gyroEnabled && !gyroActive) || (requireAccel && !accelActive)) {
            result = "Calibration unavailable. " + (gyroEnabled && !gyroActive ?
                    "Gyroscope registration failed." : "Accelerometer registration failed.");
            stop();
            done.accept(false);
            return;
        }
        if (!gyroActive && !accelActive) {
            result = "Calibration skipped. Motion sensors are disabled.";
            done.accept(true);
            return;
        }
        result = "Collecting stationary Android motion samples…";
        calibration = new StationaryMotion(gyroActive, accelActive);
        completion = done;
        main.postDelayed(timeout, 3500);
    }

    private void finishCalibration(boolean valid) {
        if (calibration == null) return;
        if (valid) {
            calibration.applyBias(bias);
            valid = reports.saveMotionCalibration(calibrationEpoch, bias);
        }
        result = (valid ? "Calibration accepted. " : "Calibration timed out. ") + calibration.summary(bias);
        if (valid) lastValid = "\nLast valid calibration: " + calibration.summary(bias);
        calibration = null;
        java.util.function.Consumer<Boolean> done = completion;
        stop();
        done.accept(valid);
    }

    @Override public void onSensorChanged(SensorEvent event) {
        if (owner != this || event.timestamp < registrationTime) return;
        long callback = dev.kishilab.diagnostics.LiveLatency.INSTANCE.enabled(
                dev.kishilab.diagnostics.LiveLatency.INPUT) ? System.nanoTime() : 0;
        long age = callback == 0 ? -1 : android.os.SystemClock.elapsedRealtimeNanos() - event.timestamp;
        float[] values = event.values;
        if (calibration != null) {
            if ((event.sensor != gyroSensor || !gyroActive) && (event.sensor != accelSensor || !accelActive))
                return;
            calibration.recordDispatchLag(android.os.SystemClock.elapsedRealtimeNanos() - event.timestamp);
            boolean accepted = event.sensor == gyroSensor
                    ? calibration.gyroscope(values, event.timestamp)
                    : calibration.acceleration(values, event.timestamp);
            if (accepted) finishCalibration(true);
            return;
        }
        if (event.sensor.getType() == Sensor.TYPE_GYROSCOPE && gyroActive) {
            if (event.timestamp <= lastGyro) return;
            lastGyro = event.timestamp;
            if (delivery != null) delivery.observed(true);

            gyro = MotionValues.convert(values[0] - bias[0], values[1] - bias[1], values[2] - bias[2], rotation, true);
        } else if (event.sensor.getType() == Sensor.TYPE_ACCELEROMETER && accelActive) {
            if (event.timestamp <= lastAccel) return;
            lastAccel = event.timestamp;
            if (delivery != null) delivery.observed(false);
            accel = MotionValues.convert(values[0], values[1], values[2], rotation, false);
        } else return;
        if (event.timestamp - lastSent >= 16_000_000) {
            lastSent = event.timestamp;
            reports.motion(gyro, accel, callback, age);
            if (delivery != null) delivery.published();
        }
    }

    @Override public void onAccuracyChanged(Sensor sensor, int accuracy) { }
}
