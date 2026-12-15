package dev.hapticbridge.mobile;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** Small JSON reader for the GitHub release feed, kept free of platform libraries so JVM tests can use it. */
final class UpdateJson {
    private final String text;
    private int index;

    private UpdateJson(String text) {
        this.text = text;
    }

    static Object parse(String text) {
        UpdateJson reader = new UpdateJson(text);
        reader.skipWhitespace();
        Object value = reader.readValue();
        reader.skipWhitespace();
        if (reader.index != reader.text.length()) throw new IllegalArgumentException("Trailing JSON content");
        return value;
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

    private Object readValue() {
        char character = text.charAt(index);
        if (character == '{') return readObject();
        if (character == '[') return readArray();
        if (character == '"') return readString();
        if (character == 't') { expect("true"); return Boolean.TRUE; }
        if (character == 'f') { expect("false"); return Boolean.FALSE; }
        if (character == 'n') { expect("null"); return null; }
        return readNumber();
    }

    private Map<String, Object> readObject() {
        expect("{");
        Map<String, Object> object = new java.util.LinkedHashMap<String, Object>();
        skipWhitespace();
        if (peek() == '}') { index++; return object; }
        while (true) {
            skipWhitespace();
            String key = readString();
            skipWhitespace();
            expect(":");
            skipWhitespace();
            object.put(key, readValue());
            skipWhitespace();
            char character = peek();
            index++;
            if (character == '}') return object;
            if (character != ',') throw new IllegalArgumentException("Expected ',' or '}' in object");
        }
    }

    private List<Object> readArray() {
        expect("[");
        List<Object> array = new ArrayList<Object>();
        skipWhitespace();
        if (peek() == ']') { index++; return array; }
        while (true) {
            skipWhitespace();
            array.add(readValue());
            skipWhitespace();
            char character = peek();
            index++;
            if (character == ']') return array;
            if (character != ',') throw new IllegalArgumentException("Expected ',' or ']' in array");
        }
    }

    private String readString() {
        expect("\"");
        StringBuilder value = new StringBuilder();
        while (true) {
            char character = text.charAt(index++);
            if (character == '"') return value.toString();
            if (character != '\\') {
                value.append(character);
                continue;
            }
            char escape = text.charAt(index++);
            if (escape == 'u') {
                int codePoint = Integer.parseInt(text.substring(index, index + 4), 16);
                index += 4;
                value.append((char) codePoint);
            } else {
                value.append(escape == 'n' ? '\n' : escape == 'r' ? '\r' : escape == 't' ? '\t'
                        : escape == 'b' ? '\b' : escape == 'f' ? '\f' : escape);
            }
        }
    }

    private Object readNumber() {
        int start = index;
        while (index < text.length()) {
            char character = text.charAt(index);
            if ((character >= '0' && character <= '9') || character == '-' || character == '+'
                    || character == '.' || character == 'e' || character == 'E') index++;
            else break;
        }
        if (start == index) throw new IllegalArgumentException("Expected a JSON value");
        String literal = text.substring(start, index);
        if (literal.indexOf('.') < 0 && literal.indexOf('e') < 0 && literal.indexOf('E') < 0) {
            try {
                return Long.valueOf(literal);
            } catch (NumberFormatException overflow) {
                return Double.valueOf(literal);
            }
        }
        return Double.valueOf(literal);
    }

    private void expect(String literal) {
        if (!text.startsWith(literal, index)) throw new IllegalArgumentException("Expected '" + literal + "'");
        index += literal.length();
    }

    private char peek() {
        if (index >= text.length()) throw new IllegalArgumentException("Unexpected end of JSON");
        return text.charAt(index);
    }

    private void skipWhitespace() {
        while (index < text.length()) {
            char character = text.charAt(index);
            if (character == ' ' || character == '\n' || character == '\r' || character == '\t') index++;
            else break;
        }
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