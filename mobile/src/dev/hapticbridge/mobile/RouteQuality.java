package dev.hapticbridge.mobile;

/** Evaluates sustained degradation in five-second windows. Idle windows do not count. */
final class RouteQuality {
    private long received, missing, late;
    private int poorWindows;
    boolean sample(long receivedTotal, long missingTotal, long lateTotal, double jitterMs) {
        long count = receivedTotal - received, gaps = missingTotal - missing, delayed = lateTotal - late;
        received = receivedTotal; missing = missingTotal; late = lateTotal;
        if (count < 100 || gaps < 0 || delayed < 0) { poorWindows = 0; return false; }
        boolean poor = gaps * 20 > count + gaps || delayed * 10 > count || jitterMs > 40;
        poorWindows = poor ? poorWindows + 1 : 0;
        return poorWindows >= 3;
    }
}
