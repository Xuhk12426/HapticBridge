package dev.hapticbridge.mobile;

/** Controls only the Artemis listening output. Haptics and decoding remain independent. */
public final class ArtemisAudio {
    public static volatile boolean enabled = true;
    private ArtemisAudio() { }
}
