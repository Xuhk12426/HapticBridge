package dev.hapticbridge.mobile;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Semantic version parsing and ordering for release tags and Android version names. */
final class UpdateVersion implements Comparable<UpdateVersion> {
    final int major;
    final int minor;
    final int patch;
    final List<String> pre;

    private UpdateVersion(int major, int minor, int patch, List<String> pre) {
        this.major = major;
        this.minor = minor;
        this.patch = patch;
        this.pre = Collections.unmodifiableList(pre);
    }

    /** Parses "X.Y.Z" with an optional dot-separated prerelease tail, tolerating a leading "v". Returns null when malformed. */
    static UpdateVersion parse(String text) {
        if (text == null) return null;
        String value = text.trim();
        if (value.startsWith("v") || value.startsWith("V")) value = value.substring(1);
        int dash = value.indexOf('-');
        String core = dash < 0 ? value : value.substring(0, dash);
        String[] parts = core.split("\\.", -1);
        if (parts.length != 3) return null;
        int[] numbers = new int[3];
        for (int index = 0; index < 3; index++) {
            if (parts[index].isEmpty() || parts[index].length() > 9) return null;
            int number = 0;
            for (int cursor = 0; cursor < parts[index].length(); cursor++) {
                char digit = parts[index].charAt(cursor);
                if (digit < '0' || digit > '9') return null;
                number = number * 10 + (digit - '0');
            }
            numbers[index] = number;
        }
        List<String> pre = new ArrayList<String>();
        if (dash >= 0) {
            String tail = value.substring(dash + 1);
            if (tail.isEmpty()) return null;
            for (String identifier : tail.split("\\.", -1)) {
                if (identifier.isEmpty()) return null;
                for (int cursor = 0; cursor < identifier.length(); cursor++) {
                    char character = identifier.charAt(cursor);
                    boolean allowed = (character >= '0' && character <= '9') ||
                            (character >= 'a' && character <= 'z') || (character >= 'A' && character <= 'Z');
                    if (!allowed) return null;
                }
                pre.add(identifier);
            }
        }
        return new UpdateVersion(numbers[0], numbers[1], numbers[2], pre);
    }

    /** The same version without its prerelease tail, used for stable-channel ordering. */
    UpdateVersion withoutPrerelease() {
        return pre.isEmpty() ? this : new UpdateVersion(major, minor, patch, Collections.<String>emptyList());
    }

    String coreString() {
        return major + "." + minor + "." + patch;
    }

    @Override public int compareTo(UpdateVersion other) {
        if (major != other.major) return major < other.major ? -1 : 1;
        if (minor != other.minor) return minor < other.minor ? -1 : 1;
        if (patch != other.patch) return patch < other.patch ? -1 : 1;
        if (pre.isEmpty() && other.pre.isEmpty()) return 0;
        if (pre.isEmpty()) return 1;
        if (other.pre.isEmpty()) return -1;
        int shared = Math.min(pre.size(), other.pre.size());
        for (int index = 0; index < shared; index++) {
            int result = compareIdentifier(pre.get(index), other.pre.get(index));
            if (result != 0) return result;
        }
        if (pre.size() < other.pre.size()) return -1;
        return pre.size() > other.pre.size() ? 1 : 0;
    }

    private static int compareIdentifier(String left, String right) {
        boolean leftNumeric = isNumeric(left);
        boolean rightNumeric = isNumeric(right);
        if (leftNumeric && rightNumeric) {
            String leftDigits = stripZeros(left);
            String rightDigits = stripZeros(right);
            if (leftDigits.length() != rightDigits.length()) return leftDigits.length() < rightDigits.length() ? -1 : 1;
            return leftDigits.compareTo(rightDigits);
        }
        if (leftNumeric) return -1;
        if (rightNumeric) return 1;
        return left.compareTo(right);
    }

    private static boolean isNumeric(String value) {
        for (int index = 0; index < value.length(); index++) {
            char character = value.charAt(index);
            if (character < '0' || character > '9') return false;
        }
        return true;
    }

    private static String stripZeros(String value) {
        int start = 0;
        while (start < value.length() - 1 && value.charAt(start) == '0') start++;
        return value.substring(start);
    }

    @Override public String toString() {
        StringBuilder text = new StringBuilder(coreString());
        if (!pre.isEmpty()) {
            text.append('-');
            for (int index = 0; index < pre.size(); index++) {
                if (index > 0) text.append('.');
                text.append(pre.get(index));
            }
        }
        return text.toString();
    }
}