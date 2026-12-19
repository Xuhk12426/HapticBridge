package dev.hapticbridge.mobile;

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
            if (digest == null) return "";
            return digest.startsWith("sha256:") ? digest.substring(7).toLowerCase(java.util.Locale.ROOT) : digest.toLowerCase(java.util.Locale.ROOT);
        }
    }

    /** Version used for ordering: the full semver on the prerelease channel, the core version for stable. */
    UpdateVersion effective(boolean prereleaseChannel) {
        return prereleaseChannel ? version : version.withoutPrerelease();
    }

    /**
     * Chooses the Android package published for one ABI. Published names use
     * "HapticBridge-Mobile-&lt;version&gt;-&lt;abi&gt;.apk". Stable releases with an RC tag
     * may also use the core version or the matching RC suffix.
     */
    Asset pickApk(String abi) {
        if (!("arm64-v8a".equals(abi) || "armeabi-v7a".equals(abi) ||
                "x86".equals(abi) || "x86_64".equals(abi))) return null;
        String versionToken = tag.startsWith("v") || tag.startsWith("V") ? tag.substring(1) : tag;
        String exact = "HapticBridge-Mobile-" + versionToken + "-" + abi + ".apk";
        for (Asset asset : assets) if (exact.equals(asset.name)) return asset;
        if (!prerelease && !version.pre.isEmpty()) {
            String core = "HapticBridge-Mobile-" + version.coreString() + "-" + abi;
            for (Asset asset : assets) if ((core + ".apk").equals(asset.name)) return asset;
            String suffix = version.toString().substring(version.coreString().length());
            for (Asset asset : assets) if ((core + suffix + ".apk").equalsIgnoreCase(asset.name)) return asset;
        }
        return null;
    }

    boolean matchesPackageVersion(String name) {
        UpdateVersion candidate = UpdateVersion.parse(name);
        return candidate != null && (candidate.compareTo(version) == 0 ||
                (!prerelease && candidate.compareTo(version.withoutPrerelease()) == 0));
    }
}
