package dev.hapticbridge.mobile;

import org.junit.Test;
import static org.junit.Assert.*;

public class WirelessConnectionIntentTest {
    @Test public void lateAutomaticScanCannotSurviveManualStop() {
        WirelessConnectionIntent gate = new WirelessConnectionIntent();
        assertTrue(gate.beginScan(false));
        long old = gate.generation();
        gate.invalidate();
        assertFalse(gate.current(old));
        assertEquals(0, gate.finishScan());
        assertTrue(gate.beginScan(false));
        assertEquals(1, gate.finishScan());
    }

    @Test public void manualScanPromotesInFlightScanEvenAfterCanceledIntent() {
        WirelessConnectionIntent gate = new WirelessConnectionIntent();
        assertTrue(gate.beginScan(false));
        assertFalse(gate.beginScan(true));
        assertEquals(2, gate.finishScan());
        assertTrue(gate.beginScan(false));
        gate.invalidate();
        assertFalse(gate.beginScan(true)); // explicit new manual request, not late autoconnect
        assertEquals(2, gate.finishScan());
        assertEquals(0, gate.finishScan());
    }

    @Test public void queuedExplicitReconnectWaitsForOldOwnerAndForegroundThenRunsOnce() {
        WirelessConnectionIntent gate = new WirelessConnectionIntent();
        int[] hits = {0};
        gate.queue(() -> hits[0]++, 1000);
        assertNull(gate.take(false, true));
        assertNull(gate.take(true, false));
        assertTrue(gate.queued());
        Runnable next = gate.take(true, true);
        assertNotNull(next); next.run();
        assertEquals(1, hits[0]);
        assertNull(gate.take(true, true));
    }

    @Test public void manualStopAndBoundedWaitingCancelQueuedReconnect() {
        WirelessConnectionIntent gate = new WirelessConnectionIntent();
        gate.queue(() -> fail("Canceled reconnect executed"), 1000);
        gate.invalidate();
        assertNull(gate.take(true, true));
        gate.queue(() -> fail("Expired reconnect executed"), 1000);
        assertFalse(gate.expire(15999));
        assertTrue(gate.expire(16000));
        assertNull(gate.take(true,true));
        assertFalse(gate.expire(20000));
    }

    @Test public void remoteStopDuringActualLiveOutputUsesOneTerminalMarkerAndStopsPlayback() throws Exception {
        java.util.concurrent.atomic.AtomicLong time = new java.util.concurrent.atomic.AtomicLong(1000000000L);
        dev.kishilab.diagnostics.LivePcmBuffer buffer =
                dev.kishilab.diagnostics.LivePcmBuffer.firmwareNative(null, time::get);
        short[] input = new short[4800];
        for (int i = 0; i < input.length / 2; i++)
            input[2*i] = (short)(12000*Math.sin(2*Math.PI*70*i/48000));
        buffer.submit(input);
        assertTrue(buffer.bufferedPairs() > 0);
        StreamingUsbState<String> usb = new StreamingUsbState<>();
        dev.kishilab.diagnostics.PcmPlayback.Stop stop = new dev.kishilab.diagnostics.PcmPlayback.Stop();
        usb.begin("attached", stop);
        assertTrue(usb.initialized(stop));

        WirelessConnectionIntent.StopCleanup cleanup = new WirelessConnectionIntent.StopCleanup();
        java.util.concurrent.atomic.AtomicInteger terminal = new java.util.concurrent.atomic.AtomicInteger();
        java.util.concurrent.CountDownLatch active = new java.util.concurrent.CountDownLatch(1);
        java.util.concurrent.atomic.AtomicReference<byte[]> lastPacket = new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.CountDownLatch resume = new java.util.concurrent.CountDownLatch(1);
        java.util.concurrent.atomic.AtomicReference<dev.kishilab.diagnostics.PcmPlayback.Result> result =
                new java.util.concurrent.atomic.AtomicReference<>();
        Thread worker = new Thread(() -> result.set(dev.kishilab.diagnostics.PcmPlayback.playLive(
                buffer, new dev.kishilab.diagnostics.PcmPlayback.Clock() {
                    public long now() { return time.get(); }
                    public void waitUntil(long deadline, dev.kishilab.diagnostics.PcmPlayback.Stop request) {
                        time.accumulateAndGet(deadline, Math::max);
                    }
                }, packet -> {
                    lastPacket.set(packet.clone());
                    boolean nonzero = false;
                    for (int i = 10; i < 58; i++) nonzero |= packet[i] != 0;
                    if (nonzero && active.getCount() > 0) {
                        active.countDown();
                        try { resume.await(); }
                        catch (InterruptedException interrupted) { Thread.currentThread().interrupt(); }
                    }
                    return packet.length;
                }, stop, (count, first, last) -> {})));
        worker.setDaemon(true);
        worker.start();
        try {
            assertTrue("actual nonzero USB packet", active.await(2, java.util.concurrent.TimeUnit.SECONDS));
            cleanup.stop(true, terminal::incrementAndGet, () -> {}, buffer, usb, time.get()); // authenticated remote stop
            cleanup.stop(true, terminal::incrementAndGet, () -> {}, buffer, usb, time.get()); // duplicate onDestroy/manual stop
            assertEquals(1, terminal.get());
            assertFalse(usb.ready("attached"));
            assertTrue(stop.requestedAt() >= 0);
            assertEquals(0, buffer.bufferedPairs());
            buffer.submit(input);
            assertEquals(0, buffer.bufferedPairs()); // closed source cannot accumulate
        } finally {
            stop.request(time.get());
            resume.countDown();
            worker.join(2000);
        }
        assertFalse("live output must terminate", worker.isAlive());
        assertNotNull(result.get());
        assertNull(result.get().error);
        assertTrue(result.get().completed > 0);
        assertTrue(result.get().stopWrites > 0);
        assertNotNull(lastPacket.get());
        for (int i = 10; i < 58; i++) assertEquals("terminal USB PCM payload sample byte " + i, 0, lastPacket.get()[i]);
    }

    @Test public void nonownerDestructionCannotPublishGlobalTerminalButStillCleansLocalResources() {
        WirelessConnectionIntent.StopCleanup cleanup = new WirelessConnectionIntent.StopCleanup();
        StreamingUsbState<String> usb = new StreamingUsbState<>();
        dev.kishilab.diagnostics.PcmPlayback.Stop stop = new dev.kishilab.diagnostics.PcmPlayback.Stop();
        usb.begin("private", stop);
        assertTrue(usb.initialized(stop));
        int[] local = {0};
        cleanup.stop(false, () -> fail("nonowner emitted global terminal"), () -> local[0]++, null, usb, 50);
        cleanup.stop(false, () -> fail("duplicate emitted global terminal"), () -> local[0]++, null, usb, 60);
        assertEquals(1, local[0]);
        assertFalse(usb.ready("private"));
        assertTrue(stop.requestedAt() >= 0);
    }

    @Test public void serviceOwnershipRequiresBothEventsAndDuplicateCallbacksAreHarmless() {
        WirelessConnectionIntent.Settlement workerFirst = new WirelessConnectionIntent.Settlement();
        assertFalse(workerFirst.workerDone());
        assertTrue(workerFirst.workerSettled());
        assertFalse(workerFirst.workerDone());
        assertTrue(workerFirst.serviceDestroyed());
        assertFalse(workerFirst.serviceDestroyed());
        assertFalse(workerFirst.workerDone());

        WirelessConnectionIntent.Settlement destroyFirst = new WirelessConnectionIntent.Settlement();
        assertFalse(destroyFirst.serviceDestroyed());
        assertFalse(destroyFirst.workerSettled());
        assertFalse(destroyFirst.serviceDestroyed());
        assertTrue(destroyFirst.workerDone());
        assertFalse(destroyFirst.workerDone());
    }
}