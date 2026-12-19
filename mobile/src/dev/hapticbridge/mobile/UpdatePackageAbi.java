package dev.hapticbridge.mobile;

import java.io.File;
import java.io.IOException;
import java.util.Enumeration;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/** Checks native library ABI availability without extracting the downloaded APK. */
final class UpdatePackageAbi {
    private UpdatePackageAbi() { }

    static boolean compatible(File apk, String[] supported) {
        if (supported == null || supported.length == 0) return false;
        boolean nativeLibrary = false, match = false;
        try (ZipFile zip = new ZipFile(apk)) {
            Enumeration<? extends ZipEntry> entries = zip.entries();
            while (entries.hasMoreElements()) {
                String name = entries.nextElement().getName();
                if (!name.startsWith("lib/") || !name.endsWith(".so")) continue;
                String[] parts = name.split("/", -1);
                if (parts.length != 3 || parts[1].isEmpty() || parts[2].isEmpty()) return false;
                nativeLibrary = true;
                for (String abi : supported) if (parts[1].equals(abi)) match = true;
            }
            return !nativeLibrary || match;
        } catch (IOException failure) {
            return false;
        }
    }
}
