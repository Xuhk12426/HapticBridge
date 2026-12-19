package dev.hapticbridge.mobile;

import java.io.IOException;
import java.io.OutputStream;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

public final class ControllerReportTests {
    public static void main(String[] args) throws Exception {
        if (ControllerReports.stick(-1) != 0 || ControllerReports.stick(0) != 128 ||
                ControllerReports.stick(1) != 255 || ControllerReports.trigger(0.5f) != 128 ||
                ControllerReports.trigger(1) != 255 || ControllerReports.hat(-1, 1) != 5)
            throw new AssertionError("Controller scaling or diagonal mapping is incorrect.");

        ControllerReports reports = new ControllerReports();
        CountDownLatch writing = new CountDownLatch(1);
        CountDownLatch unblock = new CountDownLatch(1);
        AtomicReference<Throwable> result = new AtomicReference<>();
        Thread writer = new Thread(() -> {
            try {
                reports.write(new OutputStream() {
                    @Override public void write(int value) { throw new AssertionError("Expected a complete report."); }
                    @Override public void write(byte[] data, int offset, int length) throws IOException {
                        if (length != 20) throw new AssertionError("Expected 20 bytes.");
                        writing.countDown();
                        try {
                            if (!unblock.await(2, TimeUnit.SECONDS)) throw new IOException("Fixture deadline expired.");
                        } catch (InterruptedException error) {
                            Thread.currentThread().interrupt();
                            throw new IOException(error);
                        }
                    }
                });
            } catch (Throwable error) { result.set(error); }
        });
        writer.start();
        try {
            if (!writing.await(2, TimeUnit.SECONDS)) throw new AssertionError("Writer did not start.");
            for (int i = 0; i < 32; i++) {
                reports.update(new ControllerReports.State(true, (i & 1) << 5, 8, 128, 128, 128, 128, 0, 0));
            }
        } finally {
            unblock.countDown();
            writer.join(2000);
            if (writer.isAlive()) writer.interrupt();
        }
        Throwable error = result.get();
        if (!(error instanceof IOException) || !error.getMessage().contains("overflowed"))
            throw new AssertionError("Congestion did not close the bounded controller stream.", error);
        checkCompanionRelease();
        checkGameplayMotionRelease();
        System.out.println("Controller mapping and congestion tests passed.");
    }

    private static void checkGameplayMotionRelease() throws Exception {
        ControllerReports reports = new ControllerReports();
        reports.update(new ControllerReports.State(true, 0x20, 8, 128, 128, 128, 128, 0, 0));
        reports.setGameplayMotion(true);
        reports.motion(new short[]{12, -24, 30}, new short[]{64, 128, 8192});
        java.nio.ByteBuffer packet = java.nio.ByteBuffer.wrap(firstFrame(reports));
        if (packet.getShort(30) != 12 || packet.getShort(32) != -24 || packet.getShort(40) != 8192)
            throw new AssertionError("Gameplay reports omitted calibrated motion or acceleration with gravity.");
        reports.setGameplayMotion(false);
        reports.motion(new short[]{12, -24, 30}, new short[]{64, 128, 8192});
        packet = java.nio.ByteBuffer.wrap(firstFrame(reports));
        for (int i = 30; i < 42; i++) if (packet.get(i) != 0)
            throw new AssertionError("A former gameplay owner reintroduced motion.");
        float[] bias = new float[3];
        int epoch = reports.readMotionCalibration(bias);
        reports.resetMotionCalibration();
        if (reports.saveMotionCalibration(epoch, new float[]{1, 1, 1}))
            throw new AssertionError("The previous connection published stale calibration.");
    }

    private static void checkCompanionRelease() throws Exception {
        ControllerReports reports = new ControllerReports();
        reports.update(new ControllerReports.State(true, 0x20, 8, 128, 128, 128, 128, 0, 0));
        reports.setPanel(true);
        int oldGeneration = reports.panelGeneration();
        ControllerReports.Contact finger = new ControllerReports.Contact(3, 200, 100);
        reports.contacts(finger, null, oldGeneration);
        reports.panelButton(1, true, true);
        reports.motion(new short[]{1, 2, 3}, new short[]{10, 20, 30});
        if (firstFrame(reports)[24] != (byte)0x83) throw new AssertionError("Touch fixture did not set a contact.");
        ControllerReports.MotionDelivery motion = reports.beginMotionDelivery();
        firstFrame(reports); // The fixture throws from write before the report can be sent.
        if (!motion.summary().contains("No motion transmitted")) throw new AssertionError("Counted a failed write");
        try {
            reports.write(new OutputStream() {
                @Override public void write(int value) { throw new AssertionError("Expected a block write."); }
                @Override public void write(byte[] data, int offset, int length) { Thread.currentThread().interrupt(); }
            }, true);
        } finally {
            Thread.interrupted();
            reports.endMotionDelivery(motion);
        }
        if (!motion.summary().contains("counts gyro [1, 2, 3], acceleration with gravity [10, 20, 30]"))
            throw new AssertionError("Missing the actual transmitted motion counts");

        reports.loseCompanion();
        reports.setPanel(true);
        reports.contacts(finger, null, oldGeneration);
        reports.tapClick(true, oldGeneration);
        byte[] frame = firstFrame(reports);
        for (int index = 20; index < frame.length; index++)
            if (frame[index] != 0) throw new AssertionError("An old contact or motion sample was replayed.");
        if (frame[18] != 0 || frame[11] != 0x20)
            throw new AssertionError("Virtual release altered actual physical button state.");

        reports.contacts(finger, null, reports.panelGeneration());
        reports.panelButton(2, true, true);
        reports.update(ControllerReports.UNAVAILABLE);
        frame = firstFrame(reports);
        if (frame[11] != 0 || frame[18] != 0 || frame[19] != 0 || frame[24] != 0)
            throw new AssertionError("Detach retained input.");
    }

    private static byte[] firstFrame(ControllerReports reports) throws Exception {
        byte[][] captured = {null};
        IOException complete = new IOException("Fixture report captured");
        try {
            reports.write(new OutputStream() {
                @Override public void write(int value) { throw new AssertionError("Expected a block write."); }
                @Override public void write(byte[] data, int offset, int length) throws IOException {
                    captured[0] = java.util.Arrays.copyOfRange(data, offset, offset + length);
                    throw complete;
                }
            }, true);
        } catch (IOException error) {
            if (error != complete) throw error;
        }
        return captured[0];
    }
}
