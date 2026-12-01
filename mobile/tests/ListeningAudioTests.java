package dev.hapticbridge.mobile;

public final class ListeningAudioTests {
    public static void main(String[] args) {
        if (ListeningAudio.shouldFlush(true, 5_000_000) ||
                ListeningAudio.shouldFlush(true, 25_000_000) ||
                !ListeningAudio.shouldFlush(true, 100_000_000) ||
                !ListeningAudio.shouldFlush(false, 0))
            throw new AssertionError("Listening audio flushes during normal packet gaps or retains disabled audio.");
        System.out.println("Listening audio drain policy passed.");
    }
}
