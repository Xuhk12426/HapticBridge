package dev.hapticbridge.mobile;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** One GitHub release entry with its Android package selection rules. */
final class UpdateRelease {
    final String tag;
    final String title;
    final String htmlUrl;
    final String publishedAt;
    final String body;
    final boolean prerelease;
    final UpdateVersion version;
    final List<Asset> assets;

    UpdateRelease(String tag, String title, String htmlUrl, String publishedAt, String body,
            boolean prerelease, UpdateVersion version, List<Asset> assets) {
        this.tag = tag;
        this.title = title;
        this.htmlUrl = htmlUrl;
        this.publishedAt = publishedAt;
        this.body = body;
        this.prerelease = prerelease;
        this.version = version;
        this.assets = Collections.unmodifiableList(assets);
    }

    static final class Asset {
        final String name;
        final String url;
        final String digest;
        final long size;

        Asset(String name, String url, String digest, long size) {
            this.name = name;
            this.url = url;
            this.digest = digest;
            this.size = size;
        }

        /** The lowercase SHA-256 hex published by GitHub, or empty when absent. */
        String sha256() {
            return digest.startsWith("sha256:") ? digest.substring(7).toLowerCase(java.util.Locale.ROOT) : digest.toLowerCase(java.util.Locale.ROOT);
        }
    }

    /** Version used for ordering: the full semver on the prerelease channel, the core version for stable. */
    UpdateVersion effective(boolean prereleaseChannel) {
        return prereleaseChannel ? version : version.withoutPrerelease();
    }

    /**
     * Chooses the Android package published for one ABI. Published names use
     * "HapticBridge-Mobile-&lt;version&gt;-&lt;abi&gt;.apk"; some stable releases also carry an
     * "-RC&lt;n&gt;" suffix variant. The exact versioned name wins, then the core version name,
     * then a deterministic name order so selection never changes between checks.
     */
    Asset pickApk(String abi) {
        if (abi == null || assets.isEmpty()) return null;
        List<Asset> compatible = new ArrayList<Asset>();
        for (Asset asset : assets) {
            String name = asset.name;
            if (name == null || !name.startsWith("HapticBridge-Mobile-") || !name.endsWith(".apk")) continue;
            if (!name.contains("-" + abi + ".") && !name.contains("-" + abi + "-")) continue;
            compatible.add(asset);
        }
        if (compatible.isEmpty()) return null;
        String versionToken = tag.startsWith("v") || tag.startsWith("V") ? tag.substring(1) : tag;
        String exact = "HapticBridge-Mobile-" + versionToken + "-" + abi + ".apk";
        for (Asset asset : compatible) if (exact.equals(asset.name)) return asset;
        String corePrefix = "HapticBridge-Mobile-" + version.coreString() + "-" + abi + ".";
        for (Asset asset : compatible) if (asset.name.startsWith(corePrefix)) return asset;
        Collections.sort(compatible, (left, right) -> left.name.compareTo(right.name));
        return compatible.get(0);
    }
}