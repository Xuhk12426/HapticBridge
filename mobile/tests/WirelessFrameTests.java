package dev.hapticbridge.mobile;

import dev.kishilab.diagnostics.LivePcmBuffer;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.EOFException;
import java.io.IOException;

public final class WirelessFrameTests {
    public static void main(String[] args) throws Exception {
        LivePcmBuffer idle = new LivePcmBuffer();
        try {
            read(idle, new long[]{0, -1}, new long[]{0, 100}, new long[]{999, 1099});
        } catch (EOFException expected) {
            if (idle.bufferedPairs() != 20) throw new AssertionError("Idle discarded the pending waveform tail.");
        }
        rejected(new long[]{0, 0}, new long[]{0, 5}, new long[]{1000, 1005}, "Invalid");
        LivePcmBuffer late = new LivePcmBuffer();
        try {
            read(late, new long[]{0, 1, 2}, new long[]{0, 5, 95}, new long[]{1000, 1090, 1095});
        } catch (EOFException expected) {
            late.markIdle();
            if (late.bufferedPairs() != 60 || late.concealedPairs() != 20)
                throw new AssertionError("A late packet erased valid samples or lost its silence interval.");
        }
        rejected(new long[]{-2}, new long[]{0}, new long[]{1000}, "Invalid");
        pairingOutcomes();
        stoppedTransportDrainsTerminalAck();
        discoveryIdentity();
        LivePcmBuffer gap = new LivePcmBuffer();
        try {
            read(gap, new long[]{0, 2}, new long[]{0, 10}, new long[]{1000, 1010});
        } catch (EOFException expected) {
            gap.markIdle();
            if (gap.bufferedPairs() != 60 || gap.concealedPairs() != 20)
                throw new AssertionError("A brief gap erased valid samples or lost its silence interval.");
        }
        System.out.println("Wireless frame tests passed.");
    }

    private static void discoveryIdentity() {
        String pinned = "a7";
        java.util.List<HostDiscovery.Host> hosts = java.util.Arrays.asList(
                new HostDiscovery.Host("192.168.1.4", "Windows PC", "b8"),
                new HostDiscovery.Host("192.168.1.9", "Windows PC", "A7"));
        if (!"192.168.1.9".equals(HostDiscovery.addressFor(hosts, pinned, "192.168.1.4")))
            throw new AssertionError("A saved identity did not follow its discovered address.");
        if (!"192.168.1.4".equals(HostDiscovery.addressFor(hosts, "a8", "192.168.1.4")))
            throw new AssertionError("A different discovered identity replaced the fallback address.");
    }

    private static void pairingOutcomes() throws Exception {
        try {
            WirelessReceiver.readVersion(new DataInputStream(new ByteArrayInputStream(new byte[0])), true);
            throw new AssertionError("Accepted an interrupted handshake.");
        } catch (EOFException expected) { }
        try {
            WirelessReceiver.readVersion(new DataInputStream(new ByteArrayInputStream(
                    new byte[]{'H', 'B', 'N', 'O'})), true);
            throw new AssertionError("Accepted an explicitly rejected token.");
        } catch (WirelessReceiver.PairingException expected) {
            if (!expected.getMessage().contains("token")) throw expected;
        }
        ByteArrayOutputStream response = new ByteArrayOutputStream();
        DataOutputStream wire = new DataOutputStream(response);
        byte[] reason = "VIIPER backend unavailable".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        wire.writeInt(0x48424345);
        wire.writeShort(reason.length);
        wire.write(reason);
        try {
            WirelessReceiver.readVersion(new DataInputStream(new ByteArrayInputStream(response.toByteArray())), true, true);
            throw new AssertionError("A failed controller acquisition was accepted.");
        } catch (WirelessReceiver.PairingException expected) {
            if (!"VIIPER backend unavailable".equals(expected.getMessage())) throw expected;
        }
        response.reset();
        reason = WirelessReceiver.PROFILING_WAIT.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        wire.writeInt(0x48424345);
        wire.writeShort(reason.length);
        wire.write(reason);
        try {
            WirelessReceiver.readVersion(new DataInputStream(new ByteArrayInputStream(response.toByteArray())), true, true);
            throw new AssertionError("Profiling wait allowed controller acquisition.");
        } catch (WirelessReceiver.ProfilingWaitException expected) {
            if (!WirelessReceiver.PROFILING_WAIT.equals(expected.getMessage())) throw expected;
        }
        response.reset();
        reason = WirelessReceiver.ADAPTER_WAIT.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        wire.writeInt(0x48424345);
        wire.writeShort(reason.length);
        wire.write(reason);
        try {
            WirelessReceiver.readVersion(new DataInputStream(new ByteArrayInputStream(response.toByteArray())), true, true);
            throw new AssertionError("Adapter maintenance allowed controller acquisition.");
        } catch (WirelessReceiver.MaintenanceWaitException expected) {
            if (!WirelessReceiver.ADAPTER_WAIT.equals(expected.getMessage())) throw expected;
        }
    }

    private static void rejected(long[] sequence, long[] sent, long[] received, String reason) throws Exception {
        try {
            read(new LivePcmBuffer(), sequence, sent, received);
            throw new AssertionError("Invalid frame accepted.");
        } catch (IOException error) {
            if (error.getMessage() == null || !error.getMessage().contains(reason)) throw error;
        }
    }

    private static void stoppedTransportDrainsTerminalAck() throws Exception {
        SessionEvents.begin("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa");
        SessionEvents.intentional();
        if (!SessionEvents.finishing()) throw new AssertionError("Missing terminal marker");
        byte[] terminal = null, event;
        while ((event = SessionEvents.next(true)) != null)
            if ((event[24] & 255) == SessionEvents.Event.INTENTIONAL_STOP.ordinal()) terminal = event;
        if (terminal == null) throw new AssertionError("Terminal event absent");
        ControllerReports reports = new ControllerReports();
        reports.startTransport(); reports.setGameControlProtocolSupported(true);
        reports.controllerStatus(true); reports.stopTransport();
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        DataOutputStream out = new DataOutputStream(bytes);
        byte[] ready = new byte[960]; ready[0] = 1;
        byte[] catalog = new byte[960]; catalog[1] = 1; // valid empty catalog
        byte[] ack = new byte[960]; System.arraycopy(terminal, 0, ack, 0, 16);
        out.writeLong(-2); out.writeLong(0); out.write(ready);
        out.writeLong(-9); out.writeLong(0); out.write(catalog);
        out.writeLong(-8); out.writeLong(0); out.write(ack);
        try (WirelessReceiver receiver = new WirelessReceiver()) {
            java.lang.reflect.Field durable = WirelessReceiver.class.getDeclaredField("durableEvents");
            durable.setAccessible(true); durable.setBoolean(receiver, true);
            java.lang.reflect.Method read = WirelessReceiver.class.getDeclaredMethod("readFrames",
                    DataInputStream.class, LivePcmBuffer.class, java.util.function.LongSupplier.class,
                    ControllerReports.class, dev.kishilab.diagnostics.LiveLatency.class, boolean.class);
            read.setAccessible(true);
            try { read.invoke(receiver, new DataInputStream(new ByteArrayInputStream(bytes.toByteArray())),
                    new LivePcmBuffer(), (java.util.function.LongSupplier) () -> 1000L, reports, null, true); }
            catch (java.lang.reflect.InvocationTargetException end) {
                if (!(end.getCause() instanceof EOFException)) throw end;
            }
        }
        if (reports.companionReady || reports.gameCatalogReceived() || SessionEvents.finishing())
            throw new AssertionError("Stopping reader revived readiness/catalog or failed to consume terminal ACK");
    }

    private static void read(LivePcmBuffer buffer, long[] sequences, long[] sent, long[] received) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        DataOutputStream frames = new DataOutputStream(bytes);
        for (int i = 0; i < sequences.length; i++) {
            frames.writeLong(sequences[i]);
            frames.writeLong(sent[i]);
            frames.write(new byte[960]);
        }
        try (WirelessReceiver receiver = new WirelessReceiver()) {
            int[] next = {0};
            receiver.readFrames(new DataInputStream(new ByteArrayInputStream(bytes.toByteArray())),
                    buffer, () -> received[next[0]++]);
        }
    }
}
