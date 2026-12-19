package dev.hapticbridge.mobile;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.Signature;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.Base64;
import java.util.Locale;

/** Cryptographic validation for the existing HBAP1 host association format. */
final class AssociationProof {
    static final int MAX_BYTES = 4096;
    private static final String UUID = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}";
    private static final String PIN = "[0-9a-f]{64}";

    private AssociationProof() { }

    static String[] verify(String document, String authenticatedPin) throws Exception {
        String[] lines = document == null ? new String[0] : document.split("\n", -1);
        if (document == null || document.length() > MAX_BYTES || lines.length != 6 || !lines[5].isEmpty() ||
                !lines[0].equals("HBAP1") || !lines[1].matches(UUID) || !lines[2].matches(PIN) ||
                authenticatedPin == null || !authenticatedPin.matches("[0-9a-fA-F]{64}"))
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
}
