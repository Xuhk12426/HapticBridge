package dev.hapticbridge.mobile;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.Signature;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.Base64;
import java.util.Locale;

/** Verifies an explicit association signed by the currently authenticated HapticBridge host. */
public final class HostAssociation {
    private static final String UUID = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}";
    private static final String PIN = "[0-9a-f]{64}";

    private HostAssociation() { }

    public static final int MAX_BYTES = 4096;

    static String[] verify(String document, String authenticatedPin) throws Exception {
        String[] lines = document.split("\n", -1);
        if (document.length() > MAX_BYTES || lines.length != 6 || !lines[5].isEmpty() ||
                !lines[0].equals("HBAP1") || !lines[1].matches(UUID) || !lines[2].matches(PIN))
            throw new IllegalArgumentException("Invalid host association format");
        byte[] der = Base64.getDecoder().decode(lines[3]);
        X509Certificate certificate = (X509Certificate)CertificateFactory.getInstance("X.509")
                .generateCertificate(new java.io.ByteArrayInputStream(der));
        certificate.checkValidity();
        if (!pin(certificate).equalsIgnoreCase(authenticatedPin))
            throw new SecurityException("Association was signed for another HapticBridge connection");
        Signature verifier = Signature.getInstance("SHA256withRSA");
        verifier.initVerify(certificate);
        verifier.update(("HBAP1\n" + lines[1] + "\n" + lines[2] + "\n").getBytes(StandardCharsets.US_ASCII));
        if (!verifier.verify(Base64.getDecoder().decode(lines[4])))
            throw new SecurityException("Invalid host association signature");
        return new String[]{lines[1], lines[2]};
    }

    static String pin(X509Certificate certificate) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(certificate.getEncoded());
        StringBuilder hex = new StringBuilder(64);
        for (byte value : digest) hex.append(String.format(Locale.ROOT, "%02x", value & 255));
        return hex.toString();
    }

    public static String status(android.content.Context context, String uuid, X509Certificate apollo) {
        String hapticPin = StreamingService.authenticatedHostPin();
        if (hapticPin == null) return "Connect HapticBridge to the PC before launching.";
        if (uuid == null || apollo == null) return "Pair this Apollo host in Artemis before launching.";
        String proof = context.getSharedPreferences("artemis_associations", 0).getString(hapticPin, null);
        if (proof == null) return "Import the matching host association in HapticBridge Diagnostics.";
        try {
            String[] binding = verify(proof, hapticPin);
            if (!binding[0].equalsIgnoreCase(uuid) || !binding[1].equals(pin(apollo)))
                return "Apollo host mismatch. Select the paired host associated with this HapticBridge PC.";
        } catch (Exception exception) {
            return "Host association could not be verified. Re-export it from the intended PC.";
        }
        return "Host verified. Game launch requires exclusive HapticBridge controller ownership.";
    }

    static void importDocument(android.app.Activity activity, android.net.Uri uri) throws Exception {
        String hapticPin = StreamingService.authenticatedHostPin();
        if (hapticPin == null) throw new IllegalStateException("Connect HapticBridge to the PC first.");
        try (java.io.InputStream input = activity.getContentResolver().openInputStream(uri)) {
            if (input == null) throw new java.io.IOException("Could not read association.");
            java.io.ByteArrayOutputStream document = new java.io.ByteArrayOutputStream();
            byte[] chunk = new byte[1024];
            for (int count; (count = input.read(chunk)) != -1;) {
                if (count == 0 || document.size() + count > MAX_BYTES)
                    throw new java.io.IOException("Association exceeds size limit.");
                document.write(chunk, 0, count);
            }
            String proof = new String(document.toByteArray(), StandardCharsets.US_ASCII);
            verify(proof, hapticPin);
            if (!hapticPin.equals(StreamingService.authenticatedHostPin()))
                throw new IllegalStateException("The HapticBridge connection changed during import.");
            activity.getSharedPreferences("artemis_associations", 0).edit().putString(hapticPin, proof).apply();
        }
    }
}
