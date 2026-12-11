package dev.hapticbridge.mobile;

import java.util.Locale;

/** Identity-keyed record selection and migration, separated from Android storage APIs. */
final class AssociationPreferences {
    interface Store {
        String get(String key);
        void put(String key, String value);
    }

    interface Validator { boolean valid(String proof); }

    private AssociationPreferences() { }

    static String key(String hapticPin, String uuid, String apolloPin) {
        return "v2:" + hapticPin.toLowerCase(Locale.ROOT) + ":" + uuid.toLowerCase(Locale.ROOT) + ":" +
                apolloPin.toLowerCase(Locale.ROOT);
    }

    static String find(Store store, String hapticPin, String uuid, String apolloPin, Validator validator) {
        String target = key(hapticPin, uuid, apolloPin);
        String proof = store.get(target);
        if (proof != null) return proof;
        String legacy = store.get(hapticPin);
        if (legacy == null && !hapticPin.equals(hapticPin.toLowerCase(Locale.ROOT)))
            legacy = store.get(hapticPin.toLowerCase(Locale.ROOT));
        if (legacy == null || !validator.valid(legacy)) return null;
        store.put(target, legacy);
        return legacy;
    }

    static void putIfAbsent(Store store, String hapticPin, String uuid, String apolloPin,
            String proof, Validator validator) {
        if (proof == null || !validator.valid(proof))
            throw new SecurityException("The association does not match the selected HapticBridge and Apollo identities.");
        String target = key(hapticPin, uuid, apolloPin);
        String existing = store.get(target);
        if (existing != null && validator.valid(existing)) return;
        store.put(target, proof);
    }
}
