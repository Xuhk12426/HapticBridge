# HapticBridge 2.2.7 Alpha 1

**Windows 2.2.7 + Android Mobile 2.2.6** · Public prerelease

HapticBridge turns an Android phone and Razer Kishi V2 Pro into a wireless virtual DualSense for Windows PC games. Play on your PC monitor while the phone provides touchpad, motion controls, and the connection to the controller.

## What’s new

- **DualSense Wireless** is a main Windows tab with automatic pairing readiness, phone and controller status, and saved-device management.
- **Standalone controller input and native stereo game haptics** use VIIPER/USB-IP and direct HyperSense playback. Standalone mode needs no Apollo, Artemis, Razer Cortex, or virtual audio cables.
- **PIN pairing** works over your local network. Saved PCs reconnect with their existing trust. Apollo / Artemis compatibility is available separately.
- **Touchpad, virtual DualSense buttons, phone motion, and optional game audio** share the wireless session. Phone audio has separate volume control.
- **Testing** shows live input, touch trails, and motion, and can send left and right haptic cues. The controller dims and clears stale input when disconnected.
- **Mobile USB setup** requests access when the Kishi is detected. An attached USB host peripheral shows OTG enabled. On Vivo, USB setup can open the system OTG page.

## Getting started

1. Extract the Windows ZIP and keep the files together. Windows 11 x64 needs the .NET 10 Desktop Runtime and a working VIIPER/USB-IP setup.
2. Install the Mobile APK on Android 10 or later. Attach the Kishi V2 Pro and grant USB access when Android asks.
3. Open HapticBridge on both devices on the same Wi-Fi network. Select the PC on Mobile, enter the phone’s PIN on Windows, then confirm the match on the phone. Open **Testing** to check the controller.

## Initial testing and known issue

The project owner passed initial hands-on checks of the basic features. The Windows regression suite passed all 137 tests, including cross-language TLS interoperability. The Mobile host suite also passed.

**Haptic strength is still unresolved.** Some game effects can feel weaker than on HapticBridge 1.x. Further haptic tuning and wider hardware testing are pending.

The Windows and Mobile artifacts were built from local checkpoint `e0cdd9f`. SHA-256 checksums are included with the downloads.
