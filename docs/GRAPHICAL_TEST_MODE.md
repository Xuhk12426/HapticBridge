# Windows graphical tester

Open **DualSense Wireless** to check pairing and session readiness, then open **Testing** to visualize input. Windows accepts PIN requests on app launch. Testing observes the existing session without creating a separate controller or listener. Pulse Trail and the PC speaker and DualSense tests are below the graphical tester.

The source line reports **Windows HID readback** once the app receives a valid report from one USB/IP DualSense using shared read access. It falls back to **Report sent to VIIPER** if Windows HID access is unavailable. The fallback decodes the same final V5 bytes that were sent to the backend. Motion shows the reported values in nominal units. Mobile does not signal whether each sensor is enabled. The two touch trails use received positions and expire after 750 ms. The tester dims the controller, clears stale input and trails, and marks motion unavailable when the controller disconnects. An authenticated phone waiting for the Kishi remains in the waiting state. Haptic testing only mode still allows paired haptic cues without creating a virtual controller.

The grip controls use the existing paired connection. During a cue, the diagnostic waveform owns the haptic stream. Stop returns ownership to live game haptics. The meters show peak haptic PCM written to the connection, before the Mobile safety limits. A digital meter does not establish playback or physical vibration. The audio test plays left and right speaker tones through the selected Windows audio endpoint when listening audio is configured. Adjust phone playback and volume on Mobile.

The layered DualSense illustration is Xuezhou Dai's MIT-licensed artwork. The native WPF reader uses its component geometry. The license ships in the Windows output next to the assets. [Artwork attribution](https://github.com/hammadxcm/playstation-controller-tester/blob/main/LICENSES.md#controller-artwork) · [Upstream project](https://github.com/daidr/dualsense-tester)

Use the Windows and Mobile 2.3.3 pair. Check HID readback, controller input, motion, game audio, and both grip cues with the paired hardware.
