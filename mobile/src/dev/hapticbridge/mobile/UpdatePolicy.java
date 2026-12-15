package dev.hapticbridge.mobile;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Chooses the newest applicable release for one installed version and channel. */
final class UpdatePolicy {
    private UpdatePolicy() { }

    /**
     * Returns the newest release newer than the installed version for the selected channel,
     * or null when nothing applies. The stable channel ignores prerelease publications and
     * orders by core version, so an "-rc" stable tag compares as its release version.
     * The prerelease channel considers every publication and orders by full semver.
     */
    static UpdateRelease pick(List<UpdateRelease> releases, UpdateVersion installed, boolean prereleaseChannel) {
        if (releases == null || installed == null) return null;
        List<UpdateRelease> candidates = new ArrayList<UpdateRelease>();
        for (UpdateRelease release : releases) {
            if (release == null || release.version == null) continue;
            if (!prereleaseChannel && release.prerelease) continue;
            candidates.add(release);
        }
        if (candidates.isEmpty()) return null;
        Collections.sort(candidates, (left, right) -> {
            int result = right.effective(prereleaseChannel).compareTo(left.effective(prereleaseChannel));
            if (result != 0) return result;
            return String.valueOf(right.publishedAt).compareTo(String.valueOf(left.publishedAt));
        });
        for (UpdateRelease release : candidates)
            if (release.effective(prereleaseChannel).compareTo(installed) > 0) return release;
        return null;
    }
}