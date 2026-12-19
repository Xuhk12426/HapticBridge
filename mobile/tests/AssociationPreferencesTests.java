package dev.hapticbridge.mobile;

import java.util.HashMap;
import java.util.Map;

public final class AssociationPreferencesTests {
    private static final String HOST = "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789";
    private static final String UUID_A = "e44d8eab-3192-47d4-bfca-68c150f4f457";
    private static final String UUID_B = "9cf5d5ca-fbad-491e-a5ca-95f7c66c8c53";
    private static final String APOLLO_A = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    private static final String APOLLO_B = "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff";

    public static void main(String[] args) {
        MapStore store = new MapStore();
        String legacyKey = HOST.toUpperCase(java.util.Locale.ROOT);
        store.put(legacyKey, "valid-proof-a");
        String migrated = AssociationPreferences.find(store, HOST.toUpperCase(java.util.Locale.ROOT),
                UUID_A, APOLLO_A, value -> value.equals("valid-proof-a"));
        if (!"valid-proof-a".equals(migrated) ||
                !store.values.containsKey(AssociationPreferences.key(HOST, UUID_A, APOLLO_A)) ||
                !store.values.containsKey(legacyKey))
            throw new AssertionError("A valid legacy association was not retained and migrated.");
        String reused = AssociationPreferences.find(store, HOST, UUID_A, APOLLO_A,
                value -> value.equals("valid-proof-a"));
        if (!"valid-proof-a".equals(reused))
            throw new AssertionError("A valid association for the exact identity was not reused.");

        String other = AssociationPreferences.find(store, HOST, UUID_B, APOLLO_B,
                value -> value.equals("valid-proof-b"));
        if (other != null || store.values.containsKey(AssociationPreferences.key(HOST, UUID_B, APOLLO_B)))
            throw new AssertionError("A legacy proof for another Apollo identity was reused.");
        AssociationPreferences.putIfAbsent(store, HOST, UUID_B, APOLLO_B, "valid-proof-b", value -> value.startsWith("valid-proof-"));
        AssociationPreferences.putIfAbsent(store, HOST, UUID_A, APOLLO_B, "valid-proof-c", value -> value.startsWith("valid-proof-"));
        if (store.values.size() != 4 || !store.values.containsKey(AssociationPreferences.key(HOST, UUID_A, APOLLO_B)))
            throw new AssertionError("Multiple Apollo hosts did not retain independent records.");

        AssociationPreferences.putIfAbsent(store, HOST, UUID_A, APOLLO_A, "valid-proof-replacement",
                value -> value.startsWith("valid-proof-"));
        if (!"valid-proof-a".equals(store.get(AssociationPreferences.key(HOST, UUID_A, APOLLO_A))))
            throw new AssertionError("An idempotent write replaced an existing valid association.");
        try {
            AssociationPreferences.putIfAbsent(store, HOST, UUID_B, APOLLO_B, "bad", value -> value.startsWith("valid-proof-"));
            throw new AssertionError("A conflicting association overwrote the existing record.");
        } catch (SecurityException expected) { }
        String repairKey = AssociationPreferences.key(HOST, UUID_B, APOLLO_B);
        store.put(repairKey, "damaged-proof");
        AssociationPreferences.putIfAbsent(store, HOST, UUID_B, APOLLO_B, "valid-proof-repaired",
                value -> value.startsWith("valid-proof-"));
        if (!"valid-proof-repaired".equals(store.get(repairKey)))
            throw new AssertionError("A validated association could not repair a damaged exact-identity record.");
        System.out.println("Association migration, multi-host keys, and conflict protection passed.");
    }

    private static final class MapStore implements AssociationPreferences.Store {
        final Map<String, String> values = new HashMap<>();
        @Override public String get(String key) { return values.get(key); }
        @Override public void put(String key, String value) { values.put(key, value); }
    }
}
