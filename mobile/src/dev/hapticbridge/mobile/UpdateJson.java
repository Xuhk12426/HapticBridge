package dev.hapticbridge.mobile;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** Small JSON reader for the GitHub release feed, kept free of platform libraries so JVM tests can use it. */
final class UpdateJson {
    static Object parse(String text) {
        return dev.kishilab.diagnostics.BoundedJson.parse(text);
    }

    /** Maps the public release feed to release records, skipping drafts and unusable entries. */
    static List<UpdateRelease> releases(String json) {
        Object root = parse(json);
        if (!(root instanceof List)) throw new IllegalArgumentException("Expected a release list");
        List<UpdateRelease> releases = new ArrayList<UpdateRelease>();
        for (Object item : (List<?>) root) {
            if (!(item instanceof Map)) throw new IllegalArgumentException("Expected release objects");
            Map<?, ?> entry = (Map<?, ?>) item;
            if (bool(entry, "draft")) continue;
            String tag = string(entry, "tag_name");
            UpdateVersion version = UpdateVersion.parse(tag);
            if (tag == null || version == null) continue;
            List<UpdateRelease.Asset> assets = new ArrayList<UpdateRelease.Asset>();
            Object assetList = entry.get("assets");
            if (assetList instanceof List) {
                for (Object assetItem : (List<?>) assetList) {
                    if (!(assetItem instanceof Map)) continue;
                    Map<?, ?> asset = (Map<?, ?>) assetItem;
                    String name = string(asset, "name");
                    String url = string(asset, "browser_download_url");
                    if (name == null || url == null) continue;
                    assets.add(new UpdateRelease.Asset(name, url, string(asset, "digest") == null ? "" : string(asset, "digest"), number(asset, "size")));
                }
            }
            releases.add(new UpdateRelease(tag, string(entry, "name"), string(entry, "html_url"),
                    string(entry, "published_at"), string(entry, "body"), bool(entry, "prerelease"), version, assets));
        }
        return releases;
    }

    private static String string(Map<?, ?> object, String key) {
        Object value = object.get(key);
        return value instanceof String ? (String) value : null;
    }

    private static boolean bool(Map<?, ?> object, String key) {
        return Boolean.TRUE.equals(object.get(key));
    }

    private static long number(Map<?, ?> object, String key) {
        Object value = object.get(key);
        return value instanceof Number ? ((Number) value).longValue() : 0;
    }
}