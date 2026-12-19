package dev.hapticbridge.mobile;

public final class AssociationProofTests {
    private static final String PIN = "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789";
    private static final String UUID = "e44d8eab-3192-47d4-bfca-68c150f4f457";

    public static void main(String[] args) throws Exception {
        reject(null);
        reject("");
        reject("HBAP1\n" + UUID + "\n" + PIN + "\n%%%\ninvalid\n");
        char[] oversized = new char[AssociationProof.MAX_BYTES + 1];
        java.util.Arrays.fill(oversized, 'x');
        reject(new String(oversized));
        try {
            AssociationProof.verify("HBAP1\n" + UUID + "\n" + PIN + "\n%%%\ninvalid\n", "short");
            throw new AssertionError("A malformed Windows fingerprint was accepted.");
        } catch (IllegalArgumentException expected) { }
        System.out.println("Association proof size, framing, and malformed-input checks passed.");
    }

    private static void reject(String document) throws Exception {
        try {
            AssociationProof.verify(document, PIN);
            throw new AssertionError("Malformed association proof was accepted.");
        } catch (IllegalArgumentException | java.security.GeneralSecurityException expected) { }
    }
}
