package dev.hapticbridge.mobile;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** Automatic update logic: version ordering, release selection, JSON parsing, settings and progress helpers. */
public final class UpdateTests {
    private UpdateTests() { }

    public static void main(String[] args) {
        versionParsing();
        versionOrdering();
        releaseSelection();
        assetSelection();
        jsonFeed();
        settings();
        progressHelpers();
        installerStatus();
        packageAbi();
        System.out.println("Automatic update tests passed.");
    }

    private static void versionParsing() {
        UpdateVersion plain = UpdateVersion.parse("2.5.3");
        expect(plain != null && plain.coreString().equals("2.5.3") && plain.pre.isEmpty(), "Plain version failed to parse.");
        UpdateVersion tagged = UpdateVersion.parse("v2.6.0-alpha.1");
        expect(tagged != null && tagged.major == 2 && tagged.minor == 6 && tagged.patch == 0
                && tagged.pre.equals(Arrays.asList("alpha", "1")), "Tagged prerelease failed to parse.");
        expect(UpdateVersion.parse("2.5.3-rc3") != null, "Release candidate tag failed to parse.");
        expect(UpdateVersion.parse(null) == null, "Null version must not parse.");
        expect(UpdateVersion.parse("") == null, "Empty version must not parse.");
        expect(UpdateVersion.parse("1.2") == null, "Two-part version must not parse.");
        expect(UpdateVersion.parse("1.2.3.4") == null, "Four-part version must not parse.");
        expect(UpdateVersion.parse("1.2.3-") == null, "Empty prerelease tail must not parse.");
        expect(UpdateVersion.parse("1.2.3-alpha..1") == null, "Empty prerelease identifier must not parse.");
        expect(UpdateVersion.parse("1.2.3-alpha_beta") == null, "Underscore prerelease identifier must not parse.");
        expect(UpdateVersion.parse("1.2.x") == null, "Non-numeric core must not parse.");
        expect(UpdateVersion.parse("2.6.0-alpha.1").toString().equals("2.6.0-alpha.1"), "Version round trip failed.");
    }

    private static void versionOrdering() {
        expect(order("2.5.3", "2.5.4") < 0, "Patch ordering failed.");
        expect(order("2.5.9", "2.6.0-alpha.1") < 0, "Prerelease of the next core must outrank the previous core.");
        expect(order("2.6.0-alpha.1", "2.6.0") < 0, "Any prerelease must precede its release.");
        expect(order("2.6.0-alpha.1", "2.6.0-beta.1") < 0, "Alpha must precede beta.");
        expect(order("2.6.0-beta.1", "2.6.0-rc.1") < 0, "Beta must precede release candidate.");
        expect(order("2.6.0-rc.1", "2.6.0") < 0, "Release candidate must precede the release.");
        expect(order("2.6.0-alpha.1", "2.6.0-alpha.2") < 0, "Numeric identifiers must order numerically.");
        expect(order("2.6.0-alpha.10", "2.6.0-alpha.2") > 0, "Numeric identifiers must not compare as text.");
        expect(order("2.6.0-1", "2.6.0-alpha") < 0, "Numeric identifiers must precede alphanumeric ones.");
        expect(order("2.6.0-rc", "2.6.0-rc.1") < 0, "A shorter identifier list must precede a longer one.");
        expect(order("2.6.0-alpha.1", "2.6.0-alpha.1") == 0, "Identical versions must compare equal.");
        expect(order("2.5.3-rc3", "2.5.3") < 0, "A prerelease tag must rank below the same core release.");
        expect(UpdateVersion.parse("2.5.3-rc3").withoutPrerelease().coreString().equals("2.5.3"),
                "Stable normalization must drop the prerelease tail.");
        UpdateVersion stable = UpdateVersion.parse("2.5.3");
        expect(stable.withoutPrerelease() == stable, "Normalization must keep plain releases unchanged.");
    }

    private static void releaseSelection() {
        List<UpdateRelease> stable265 = Arrays.asList(
                releaseWithAssets("v2.6.5-alpha.5", true, "HapticBridge-Mobile-2.6.5-alpha.5-arm64-v8a.apk"),
                releaseWithAssets("v2.6.5", false, "HapticBridge-Mobile-2.6.5-arm64-v8a.apk"));
        for (boolean channel : new boolean[]{false, true}) {
            for (String installed : new String[]{"2.6.4", "2.6.5-alpha.5"}) {
                UpdateRelease upgrade = UpdatePolicy.pick(stable265, UpdateVersion.parse(installed), channel);
                expect(upgrade != null && upgrade.pickApk("arm64-v8a").name.equals("HapticBridge-Mobile-2.6.5-arm64-v8a.apk"), "Stable 2.6.5 must replace Alpha 5 and earlier stable builds.");
            }
            expect(UpdatePolicy.pick(stable265, UpdateVersion.parse("2.6.5"), channel) == null, "Stable must not downgrade to Alpha 5.");
        }
        List<UpdateRelease> next = Arrays.asList(
                releaseWithAssets("v2.6.2-alpha.6", true, "HapticBridge-Mobile-2.6.2-alpha.6-arm64-v8a.apk"));
        expect(UpdatePolicy.pick(next, UpdateVersion.parse("2.6.2-alpha.5"), true) != null,
                "Alpha 5 must select Alpha 6.");
        List<UpdateRelease> alpha5 = Arrays.asList(
                releaseWithAssets("v2.6.2-alpha.5", true, "HapticBridge-Mobile-2.6.2-alpha.5-arm64-v8a.apk"));
        for (String installed : new String[]{"2.6.1", "2.6.2-alpha.3", "2.6.2-alpha.4"}) {
            UpdateRelease selected = UpdatePolicy.pick(alpha5, UpdateVersion.parse(installed), true);
            expect(selected != null && selected.pickApk("arm64-v8a") != null,
                    "Older prereleases must select Alpha 5 directly.");
        }
        List<UpdateRelease> feed = Arrays.asList(
                release("v2.5.3-rc3", false, "2025-06-01T00:00:00Z"),
                release("v2.6.0-alpha.1", true, "2026-12-01T00:00:00Z"));
        expect(UpdatePolicy.pick(feed, UpdateVersion.parse("2.5.3"), false) == null,
                "Stable channel must ignore prereleases and equal cores.");
        expect(UpdatePolicy.pick(feed, UpdateVersion.parse("2.5.3"), true) != null
                        && UpdatePolicy.pick(feed, UpdateVersion.parse("2.5.3"), true).tag.equals("v2.6.0-alpha.1"),
                "Prerelease channel must offer the alpha build.");
        expect(UpdatePolicy.pick(feed, UpdateVersion.parse("2.6.0-alpha.1"), true) == null,
                "Prerelease channel must not offer equal versions.");
        expect(UpdatePolicy.pick(feed, UpdateVersion.parse("2.5.2"), false) != null
                        && UpdatePolicy.pick(feed, UpdateVersion.parse("2.5.2"), false).tag.equals("v2.5.3-rc3"),
                "Stable channel must offer the newer core release.");
        List<UpdateRelease> ordered = Arrays.asList(
                release("v2.6.0-alpha.1", true, "2026-12-01T00:00:00Z"),
                release("v2.6.0-alpha.2", true, "2026-12-02T00:00:00Z"));
        expect(UpdatePolicy.pick(ordered, UpdateVersion.parse("2.6.0-alpha.0"), true) != null
                        && UpdatePolicy.pick(ordered, UpdateVersion.parse("2.6.0-alpha.0"), true).tag.equals("v2.6.0-alpha.2"),
                "The newest prerelease must win.");
        List<UpdateRelease> sameCore = Arrays.asList(
                release("v2.6.0-rc1", false, "2026-11-01T00:00:00Z"),
                release("v2.6.0-rc2", false, "2026-11-05T00:00:00Z"));
        expect(UpdatePolicy.pick(sameCore, UpdateVersion.parse("2.5.3"), false) != null
                        && UpdatePolicy.pick(sameCore, UpdateVersion.parse("2.5.3"), false).tag.equals("v2.6.0-rc2"),
                "Equal cores must break by publication date.");
        expect(UpdatePolicy.pick(null, UpdateVersion.parse("2.5.3"), false) == null, "Null feed must be safe.");
        expect(UpdatePolicy.pick(feed, null, false) == null, "Null installed version must be safe.");
    }

    private static void assetSelection() {
        UpdateRelease rc = releaseWithAssets("v2.5.3-rc3", false,
                "HapticBridge-Mobile-2.5.3-arm64-v8a.apk", "HapticBridge-Mobile-2.5.3-arm64-v8a-RC3.apk",
                "HapticBridge-Mobile-2.6.0-x86.apk");
        expect(rc.pickApk("arm64-v8a") != null && rc.pickApk("arm64-v8a").name.equals("HapticBridge-Mobile-2.5.3-arm64-v8a.apk"),
                "The exact versioned asset must win over the RC-suffixed variant.");
        expect(rc.pickApk("x86") == null, "An asset for a different release must not be selected.");
        UpdateRelease legacy = releaseWithAssets("v2.5.3-rc3", false, "HapticBridge-Mobile-2.5.3-x86-RC3.apk");
        expect(legacy.pickApk("x86") != null, "The matching legacy RC suffix must be accepted.");
        expect(legacy.matchesPackageVersion("2.5.3") && !legacy.matchesPackageVersion("2.6.0"),
                "Stable RC package versions must match the release core.");
        expect(!releaseWithAssets("v2.5.3-rc3", true, "HapticBridge-Mobile-2.5.3-x86.apk").matchesPackageVersion("2.5.3"),
                "A prerelease must retain its version suffix.");
        expect(rc.pickApk("x86_64") == null, "Missing ABI must return null.");
        UpdateRelease alpha = releaseWithAssets("v2.6.0-alpha.1", true,
                "HapticBridge-Mobile-2.6.0-alpha.1-arm64-v8a.apk", "HapticBridge-Mobile-2.6.0-alpha.1-x86_64.apk");
        expect(alpha.pickApk("arm64-v8a") != null
                        && alpha.pickApk("arm64-v8a").name.equals("HapticBridge-Mobile-2.6.0-alpha.1-arm64-v8a.apk"),
                "Prerelease assets must match the full version token.");
        expect(alpha.pickApk("x86") == null, "x86 must not match an x86_64 asset.");
        expect(alpha.pickApk("x86_64") != null, "x86_64 must match its own asset.");
        expect(alpha.pickApk(null) == null, "Null ABI must return null.");
        expect(releaseWithAssets("v2.6.0-alpha.1", true, "HapticBridge-Mobile-2.6.0-x86.apk").pickApk("x86") == null,
                "A stable asset must not substitute for a prerelease.");
    }

    private static void jsonFeed() {
        String feed = "[{\"tag_name\":\"v2.6.0-alpha.1\",\"name\":\"HapticBridge 2.6.0 Alpha 1\","
                + "\"html_url\":\"https://github.com/Xuhk12426/HapticBridge/releases/tag/v2.6.0-alpha.1\","
                + "\"published_at\":\"2026-12-01T10:00:00Z\","
                + "\"body\":\"Fix \\\"USB\\\" reconnect\\nAdd Sensa HD.\","
                + "\"prerelease\":true,\"draft\":false,\"assets\":[{\"name\":\"HapticBridge-Mobile-2.6.0-alpha.1-arm64-v8a.apk\","
                + "\"browser_download_url\":\"https://example.test/arm64.apk\",\"digest\":\"sha256:ABCDEF1234\",\"size\":60000000}]},"
                + "{\"tag_name\":\"v9.9.9\",\"draft\":true,\"assets\":[]},"
                + "{\"tag_name\":\"not-a-version\",\"assets\":[]}]";
        List<UpdateRelease> releases = UpdateJson.releases(feed);
        expect(releases.size() == 1, "Draft and malformed entries must be skipped.");
        UpdateRelease release = releases.get(0);
        expect(release.tag.equals("v2.6.0-alpha.1") && release.prerelease, "Release fields must parse.");
        expect(release.body.equals("Fix \"USB\" reconnect\nAdd Sensa HD."), "JSON escapes must decode.");
        expect(release.assets.size() == 1, "Assets must parse.");
        UpdateRelease.Asset asset = release.assets.get(0);
        expect(asset.size == 60000000L, "Asset size must parse as a long.");
        expect(asset.sha256().equals("abcdef1234"), "Digest prefix and case must normalize.");
        expect(release.pickApk("arm64-v8a") == asset, "Parsed assets must be selectable.");
        try {
            UpdateJson.parse("{\"a\":1,}");
            throw new AssertionError("Malformed JSON must throw.");
        } catch (IllegalArgumentException expected) {
            // Expected.
        }
    }

    private static void settings() {
        Map<String, String> values = new HashMap<String, String>();
        UpdateSettings.Store store = new UpdateSettings.Store() {
            @Override public String get(String key) { return values.get(key); }
            @Override public void put(String key, String value) { values.put(key, value); }
        };
        expect(UpdateSettings.channel(store, UpdateVersion.parse("2.5.3")) == UpdateSettings.CHANNEL_STABLE,
                "Stable installs must default to the stable channel.");
        expect(UpdateSettings.channel(store, UpdateVersion.parse("2.6.0-alpha.1")) == UpdateSettings.CHANNEL_PRERELEASE,
                "Prerelease installs must default to the prerelease channel.");
        UpdateSettings.setChannel(store, UpdateSettings.CHANNEL_PRERELEASE);
        expect(UpdateSettings.channel(store, UpdateVersion.parse("2.5.3")) == UpdateSettings.CHANNEL_PRERELEASE,
                "The stored channel must override the default.");
        expect(UpdateSettings.checkDue(store, 0), "The first check must always be due.");
        UpdateSettings.setLastCheck(store, 1000L);
        expect(!UpdateSettings.checkDue(store, 1000L + 5L * 3600L * 1000L), "Checks inside the interval must be skipped.");
        expect(UpdateSettings.checkDue(store, 1000L + 7L * 3600L * 1000L), "Checks after the interval must run.");
        expect(UpdateSettings.lastResult(store) == null, "Missing results must read as null.");
        UpdateSettings.setLastResult(store, "Up to date.");
        expect("Up to date.".equals(UpdateSettings.lastResult(store)), "Results must round trip.");
        UpdateSettings.dismiss(store, "v2.6.0-alpha.1");
        expect("v2.6.0-alpha.1".equals(UpdateSettings.dismissed(store)), "Dismissed versions must round trip.");
    }

    private static void progressHelpers() {
        expect(UpdateDownloader.percent(50, 100) == 50, "Half progress must be 50 percent.");
        expect(UpdateDownloader.percent(0, 100) == 0, "No progress must be 0 percent.");
        expect(UpdateDownloader.percent(5, -1) == 0, "Unknown totals must stay indeterminate.");
        expect(UpdateDownloader.percent(150, 100) == 100, "Progress must clamp at 100 percent.");
        expect(UpdateDownloader.formatBytes(0).equals("0 B"), "Byte formatting failed.");
        expect(UpdateDownloader.formatBytes(2048).equals("2.0 KB"), "Kilobyte formatting failed.");
        expect(UpdateDownloader.formatBytes(5L * 1024 * 1024).equals("5.0 MB"), "Megabyte formatting failed.");
        expect(UpdateDownloader.formatBytes(-1).equals("unknown"), "Unknown sizes must read as unknown.");
        expect(UpdateDownloader.validRange("bytes 123-999/1000", 123), "A matching resume range must be accepted.");
        expect(!UpdateDownloader.validRange("bytes 0-999/1000", 123), "A mismatched resume range must be rejected.");
        expect(!UpdateDownloader.validRange(null, 123), "A missing resume range must be rejected.");
    }

    private static void packageAbi() {
        java.io.File file = null;
        try {
            file = java.io.File.createTempFile("hb-abi-test", ".apk");
            try (java.util.zip.ZipOutputStream zip = new java.util.zip.ZipOutputStream(new java.io.FileOutputStream(file))) {
                zip.putNextEntry(new java.util.zip.ZipEntry("lib/arm64-v8a/libexample.so"));
                zip.write(1);
                zip.closeEntry();
            }
            expect(UpdatePackageAbi.compatible(file, new String[]{"arm64-v8a", "armeabi-v7a"}), "Matching ABI rejected.");
            expect(!UpdatePackageAbi.compatible(file, new String[]{"x86_64"}), "Foreign ABI accepted.");
            try (java.util.zip.ZipOutputStream zip = new java.util.zip.ZipOutputStream(new java.io.FileOutputStream(file))) {
                zip.putNextEntry(new java.util.zip.ZipEntry("classes.dex"));
                zip.write(1);
                zip.closeEntry();
            }
            expect(UpdatePackageAbi.compatible(file, new String[]{"x86"}), "Java-only APK rejected.");
            try (java.io.FileOutputStream broken = new java.io.FileOutputStream(file)) { broken.write(1); }
            expect(!UpdatePackageAbi.compatible(file, new String[]{"x86"}), "Corrupt APK accepted.");
        } catch (java.io.IOException failure) {
            throw new AssertionError(failure);
        } finally {
            if (file != null) file.delete();
        }
    }

    private static void installerStatus() {
        expect(UpdateInstallStatus.behavior(UpdateInstallStatus.SUCCESS) == UpdateInstallStatus.Behavior.COMPLETE,
                "Success must complete the install report.");
        expect(UpdateInstallStatus.behavior(UpdateInstallStatus.PENDING_USER_ACTION) == UpdateInstallStatus.Behavior.CONFIRM,
                "Pending user action must launch the system confirmation, not fail the install.");
        expect(UpdateInstallStatus.behavior(8) == UpdateInstallStatus.Behavior.FAIL,
                "Failure codes must fail the install report.");
        expect(UpdateInstallStatus.behavior(-2) == UpdateInstallStatus.Behavior.FAIL,
                "Unknown negative codes must fail the install report.");
        expect(UpdateInstallStatus.behavior(Integer.MIN_VALUE) == UpdateInstallStatus.Behavior.FAIL,
                "A missing status must fail the install report.");
    }

    private static int order(String left, String right) {
        return UpdateVersion.parse(left).compareTo(UpdateVersion.parse(right));
    }

    private static UpdateRelease release(String tag, boolean prerelease, String publishedAt) {
        return new UpdateRelease(tag, tag, "https://example.test/" + tag, publishedAt, "", prerelease,
                UpdateVersion.parse(tag), new ArrayList<UpdateRelease.Asset>());
    }

    private static UpdateRelease releaseWithAssets(String tag, boolean prerelease, String... names) {
        List<UpdateRelease.Asset> assets = new ArrayList<UpdateRelease.Asset>();
        for (String name : names) assets.add(new UpdateRelease.Asset(name, "https://example.test/" + name, "", 0));
        return new UpdateRelease(tag, tag, "https://example.test/" + tag, "2026-01-01T00:00:00Z", "", prerelease,
                UpdateVersion.parse(tag), assets);
    }

    private static void expect(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
}
