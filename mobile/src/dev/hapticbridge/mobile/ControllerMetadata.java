package dev.hapticbridge.mobile;

import android.hardware.input.InputManager;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.view.InputDevice;
import dev.kishilab.diagnostics.HyperSenseOutput;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

/** Controller status envelope. Unknown attributes are omitted and each field has a length. */
final class ControllerMetadata {
    private ControllerMetadata() { }

    static byte[] snapshot(InputManager input, UsbManager manager, UsbDevice usb, boolean inputReady, boolean hapticsReady,
            String renderer, int strength, int artemisStage) {
        InputDevice device = selectGamepad(input, usb);
        if (usb == null && device != null && manager != null && device.getVendorId() != 0)
            usb = matchUsb(manager, device);
        boolean attached = usb != null || device != null;
        boolean hyperSense = usb != null && HyperSenseOutput.isCompatible(usb);
        ByteBuffer out = ByteBuffer.allocate(512);
        out.put((byte)1);
        out.put((byte)1).put((byte)1).put((byte)((attached ? 1 : 0) |
                (device != null && inputReady ? 2 : 0) | (hyperSense ? 4 : 0) |
                (hyperSense && hapticsReady ? 8 : 0)));
        out.put((byte)2).put((byte)1).put((byte)strength);
        out.put((byte)3).put((byte)1).put((byte)artemisStage);
        if (attached) {
            int vid = usb != null ? usb.getVendorId() : device.getVendorId();
            int pid = usb != null ? usb.getProductId() : device.getProductId();
            if (vid != 0 || pid != 0)
                out.put((byte)4).put((byte)4).putShort((short)vid).putShort((short)pid);
            text(out, 10, usb == null ? null : usb.getManufacturerName());
            String product = usb != null ? usb.getProductName() : null;
            text(out, 11, product != null && !product.trim().isEmpty() ? product :
                    device != null ? device.getName() : null);
            text(out, 12, usb != null ? "USB" : null);
        }
        text(out, 13, renderer);
        // Optional field so 2.5.3 hosts still parse the envelope without treating Profile F as HyperSense.
        if (UsbController.approvedSensa(usb))
            out.put((byte)15).put((byte)1).put((byte)(hapticsReady ? 3 : 1));
        // UsbDevice.getVersion() returns bcdDevice. It does not identify the installed firmware.
        return Arrays.copyOf(out.array(), out.position());
    }

    private static UsbDevice matchUsb(UsbManager manager, InputDevice input) {
        UsbDevice match = null;
        for (UsbDevice device : manager.getDeviceList().values()) {
            if (device.getVendorId() != input.getVendorId() || device.getProductId() != input.getProductId()) continue;
            if (match != null) return null;
            match = device;
        }
        return match;
    }

    private static InputDevice selectGamepad(InputManager input, UsbDevice usb) {
        if (input == null) return null;
        InputDevice match = null;
        for (int id : input.getInputDeviceIds()) {
            InputDevice device = input.getInputDevice(id);
            if (device == null || device.isVirtual() || !device.supportsSource(InputDevice.SOURCE_GAMEPAD)) continue;
            if (usb != null && (device.getVendorId() != usb.getVendorId() ||
                    device.getProductId() != usb.getProductId())) continue;
            if (match != null) return null;
            match = device;
        }
        return match;
    }

    private static void text(ByteBuffer out, int id, String value) {
        if (value == null) return;
        StringBuilder clean = new StringBuilder();
        value.codePoints().filter(codepoint -> !Character.isISOControl(codepoint))
                .limit(id == 13 ? 48 : 24).forEach(clean::appendCodePoint);
        byte[] bytes = clean.toString().trim().getBytes(StandardCharsets.UTF_8);
        if (bytes.length == 0) return;
        out.put((byte)id).put((byte)bytes.length).put(bytes);
    }
}
