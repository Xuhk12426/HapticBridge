package dev.kishilab.diagnostics;

/** Logical report positions for offline capture. Live replays use the newest due slot. */
final class SensaExperimentSchedule {
    private final long periodNs;
    private long due, sequence, skipped;

    SensaExperimentSchedule(int slotMs, long startNs) {
        if (slotMs != 10 && slotMs != 3) throw new IllegalArgumentException("Use a 10 ms or 3 ms slot.");
        periodNs = slotMs * 1_000_000L;
        due = startNs + periodNs;
    }

    /** Returns -1 while waiting. A late poll drops obsolete windows without a burst. */
    long take(long nowNs) {
        if (nowNs < due) return -1;
        long late = nowNs - due;
        long missed = late / periodNs;
        skipped += missed;
        sequence += missed;
        // Preserve source cadence for normal polls. Re-anchor after a full missed slot.
        due = missed == 0 ? Math.max(due + periodNs, nowNs + periodNs / 2) : nowNs + periodNs;
        return sequence++;
    }

    long nextNs() { return due; }
    long skipped() { return skipped; }
}
