package dev.hapticbridge.mobile;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.cert.X509Certificate;
import java.util.Locale;

/** Validates, stores and requests an association signed by the authenticated HapticBridge host. */
public final class HostAssociation {
    private HostAssociation() { }

    public static final int MAX_BYTES = AssociationProof.MAX_BYTES;

    private enum StoredState { READY, MISSING, INVALID }

    private static AssociationPreferences.Store store(android.content.SharedPreferences preferences) {
        return new AssociationPreferences.Store() {
            @Override public String get(String key) { return preferences.getString(key, null); }
            @Override public void put(String key, String proof) { preferences.edit().putString(key, proof).apply(); }
        };
    }

    private static StoredState storedState(android.content.Context context, String uuid,
            X509Certificate apollo, String hapticPin) {
        try {
            String normalizedUuid = uuid.toLowerCase(Locale.ROOT);
            String apolloPin = AssociationProof.pin(apollo).toLowerCase(Locale.ROOT);
            android.content.SharedPreferences preferences = context.getSharedPreferences("artemis_associations", 0);
            String proof = AssociationPreferences.find(store(preferences), hapticPin, normalizedUuid, apolloPin,
                    candidate -> matches(candidate, hapticPin, normalizedUuid, apolloPin));
            if (proof == null) return StoredState.MISSING;
            return matches(proof, hapticPin, normalizedUuid, apolloPin) ? StoredState.READY : StoredState.INVALID;
        } catch (Exception error) {
            android.util.Log.w("HBAssociation", "Record lookup failed: " + error.getClass().getSimpleName());
            return StoredState.INVALID;
        }
    }

    private static boolean matches(String proof, String hapticPin, String uuid, String apolloPin) {
        try {
            String[] binding = AssociationProof.verify(proof, hapticPin);
            boolean valid = binding[0].equalsIgnoreCase(uuid) && binding[1].equalsIgnoreCase(apolloPin);
            if (!valid) android.util.Log.w("HBAssociation", "Proof identity mismatch");
            return valid;
        } catch (Exception error) {
            android.util.Log.w("HBAssociation", "Proof validation failed: " + error.getClass().getSimpleName());
            return false;
        }
    }

    static String launchError(android.content.Context context, String uuid, X509Certificate apollo) {
        String hapticPin = StreamingService.authenticatedHostPin();
        if (hapticPin == null) return StreamingService.artemisUnavailable();
        if (uuid == null || apollo == null) return "Pair this Apollo host in Artemis before launching.";
        StoredState state = storedState(context, uuid, apollo, hapticPin);
        if (state == StoredState.READY) return null;
        if (state == StoredState.MISSING) return "The Apollo host is not associated with this HapticBridge PC yet.";
        return "The saved host association could not be verified. Re-import a matching association in Diagnostics.";
    }

    static boolean needsAutomaticAssociation(android.content.Context context, String uuid, X509Certificate apollo) {
        String hapticPin = StreamingService.authenticatedHostPin();
        return hapticPin != null && uuid != null && apollo != null && storedState(context, uuid, apollo, hapticPin) != StoredState.READY;
    }

    static AssociationTransfer.Transfer createTransfer(String uuid, X509Certificate apollo) throws Exception {
        String hapticPin = StreamingService.authenticatedHostPin();
        if (hapticPin == null) throw new IllegalStateException("Connect HapticBridge to Windows first.");
        return new AssociationTransfer.Transfer(uuid, AssociationProof.pin(apollo), hapticPin);
    }

    static void storeResponse(android.content.Context context, AssociationTransfer.Transfer transfer,
            AssociationTransfer.Result result) throws Exception {
        if (StreamingService.authenticatedHostPin() == null ||
                !transfer.hapticPin.equalsIgnoreCase(StreamingService.authenticatedHostPin()))
            throw new IllegalStateException("The HapticBridge connection changed during association.");
        if (result.status != 0) {
            String reason;
            if (result.status == 1) reason = "Update Windows HapticBridge to enable automatic Apollo association.";
            else if (result.status == 2) reason = "Windows could not verify Apollo. Check Remote play on your PC and make sure the local Apollo web UI responds, then retry.";
            else if (result.status == 3) reason = "The selected Apollo host does not match the Apollo installation on this PC.";
            else if (result.status == 4) reason = "Windows rejected the Apollo association request.";
            else if (result.status == 5) reason = "Association is busy. Wait a moment and retry.";
            else reason = "Windows could not establish the Apollo association.";
            throw new IOException(reason);
        }
        if (result.proof == null) throw new SecurityException("Windows returned an empty association.");
        String[] binding = AssociationProof.verify(result.proof, transfer.hapticPin);
        if (!binding[0].equalsIgnoreCase(transfer.uuid) || !binding[1].equalsIgnoreCase(transfer.apolloPin))
            throw new SecurityException("Windows returned an association for a different Apollo host.");
        android.content.SharedPreferences preferences = context.getSharedPreferences("artemis_associations", 0);
        if (!transfer.hapticPin.equalsIgnoreCase(StreamingService.authenticatedHostPin()))
            throw new IllegalStateException("The HapticBridge connection changed before the association was saved.");
        AssociationPreferences.putIfAbsent(store(preferences), transfer.hapticPin, transfer.uuid,
                transfer.apolloPin, result.proof,
                existingProof -> matches(existingProof, transfer.hapticPin, transfer.uuid, transfer.apolloPin));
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
            String[] binding = AssociationProof.verify(proof, hapticPin);
            if (!hapticPin.equals(StreamingService.authenticatedHostPin()))
                throw new IllegalStateException("The HapticBridge connection changed during import.");
            AssociationPreferences.putIfAbsent(store(activity.getSharedPreferences("artemis_associations", 0)),
                    hapticPin, binding[0], binding[1], proof,
                    existingProof -> matches(existingProof, hapticPin, binding[0], binding[1]));
        }
    }
}
