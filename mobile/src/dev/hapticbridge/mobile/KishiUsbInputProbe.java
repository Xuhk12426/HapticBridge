package dev.hapticbridge.mobile;

import android.hardware.usb.UsbConstants;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbEndpoint;
import android.hardware.usb.UsbInterface;
import android.hardware.usb.UsbManager;
import android.hardware.usb.UsbRequest;
import android.os.SystemClock;
import dev.kishilab.diagnostics.HyperSenseOutput;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.util.Arrays;
import java.util.concurrent.TimeoutException;

/** Bounded local capture of unparsed interrupt input from one known USB profile. */
final class KishiUsbInputProbe {
    static String capture(UsbManager usb, int number, boolean allowTakeover) {
        StringBuilder log = new StringBuilder();
        log.append("interface=").append(number).append(" allowKernelDetach=").append(allowTakeover).append('\n');
        try {
            UsbDevice device = null;
            for (UsbDevice candidate : usb.getDeviceList().values()) {
                if (!HyperSenseOutput.isCompatible(candidate)) continue;
                if (device != null) throw new IOException("Connect only one compatible Kishi.");
                device = candidate;
            }
            if (device == null || !usb.hasPermission(device))
                throw new IOException("Connect the Kishi V2 Pro and grant USB access in Mobile.");
            UsbInterface face = findInterface(device, number);
            UsbEndpoint endpoint = face.getEndpoint(0);
            log.append("profile=1532:0717/1.01 endpoint=0x").append(Integer.toHexString(endpoint.getAddress()))
                    .append(" maxPacket=").append(endpoint.getMaxPacketSize()).append('\n');
            log.append("wirelessBefore=").append(StreamingService.status).append('\n');
            UsbDeviceConnection connection = usb.openDevice(device);
            if (connection == null) throw new IOException("Android could not open the Kishi.");
            try {
                byte[] raw = connection.getRawDescriptors();
                if (raw != null) log.append("usbDescriptors=").append(HidProbeTranscript.hex(raw, raw.length)).append('\n');
                boolean claimed = connection.claimInterface(face, false);
                log.append("regularClaim=").append(claimed).append('\n');
                if (!claimed && allowTakeover) {
                    claimed = connection.claimInterface(face, true);
                    log.append("claimWithKernelDetachAllowed=").append(claimed).append('\n');
                }
                if (!claimed) throw new IOException("Android did not grant exclusive access to that input interface.");
                try {
                    int length = HidProbeTranscript.descriptorLength(raw, number);
                    if (length > 0) {
                        byte[] descriptor = new byte[length];
                        int count = connection.controlTransfer(0x81, 6, 0x2200, number, descriptor, length, 500);
                        log.append("reportDescriptor=").append(count).append('/').append(length).append(' ')
                                .append(HidProbeTranscript.hex(descriptor, Math.max(0, Math.min(count, length)))).append('\n');
                    }
                    captureReports(connection, endpoint, log);
                } finally {
                    log.append("released=").append(connection.releaseInterface(face)).append('\n');
                }
            } finally {
                connection.close();
            }
        } catch (IOException | RuntimeException error) {
            log.append("error=").append(error.getMessage()).append('\n');
        }
        log.append("wirelessAfter=").append(StreamingService.status).append('\n');
        return log.toString();
    }

    private static UsbInterface findInterface(UsbDevice device, int number) throws IOException {
        if (number < 0 || number > 2) throw new IOException("Select a HID input interface from 0 to 2.");
        for (int i = 0; i < device.getInterfaceCount(); i++) {
            UsbInterface face = device.getInterface(i);
            if (face.getId() != number || face.getAlternateSetting() != 0 ||
                    face.getInterfaceClass() != UsbConstants.USB_CLASS_HID || face.getEndpointCount() != 1) continue;
            UsbEndpoint endpoint = face.getEndpoint(0);
            if (endpoint.getType() == UsbConstants.USB_ENDPOINT_XFER_INT &&
                    endpoint.getDirection() == UsbConstants.USB_DIR_IN && endpoint.getAddress() == 0x81 + number &&
                    endpoint.getMaxPacketSize() == (number == 1 ? 32 : 16)) return face;
        }
        throw new IOException("The interrupt input interface did not match the Phase 0 profile.");
    }

    private static void captureReports(UsbDeviceConnection connection, UsbEndpoint endpoint, StringBuilder log)
            throws IOException {
        int max = endpoint.getMaxPacketSize();
        ByteBuffer buffer = ByteBuffer.allocateDirect(max);
        byte[] current = new byte[max], previous = new byte[max];
        int previousLength = -1, frames = 0, changes = 0;
        UsbRequest request = new UsbRequest();
        try {
            if (!request.initialize(connection, endpoint)) throw new IOException("Could not open the interrupt reader.");
            long start = SystemClock.elapsedRealtime();
            boolean queued = false;
            try {
                while (!Thread.currentThread().isInterrupted() && SystemClock.elapsedRealtime() - start < 10_000) {
                    if (!queued) {
                        buffer.clear();
                        if (!request.queue(buffer)) throw new IOException("Could not queue the HID read.");
                        queued = true;
                    }
                    try {
                        if (connection.requestWait(200) != request) throw new IOException("The HID read was interrupted.");
                    } catch (TimeoutException idle) {
                        continue;
                    }
                    queued = false;
                    int length = buffer.position();
                    if (length == 0) continue;
                    buffer.flip();
                    buffer.get(current, 0, length);
                    frames++;
                    if (length == previousLength && Arrays.equals(current, previous)) continue;
                    previousLength = length;
                    System.arraycopy(current, 0, previous, 0, current.length);
                    if (changes++ < 4096)
                        log.append(SystemClock.elapsedRealtime() - start).append(" ms ").append(length).append(' ')
                                .append(HidProbeTranscript.hex(current, length)).append('\n');
                }
            } finally {
                if (queued) request.cancel();
                log.append("reports=").append(frames).append(" changed=").append(changes).append('\n');
            }
        } finally {
            request.close();
        }
    }
}
