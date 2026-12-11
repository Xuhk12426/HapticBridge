package dev.hapticbridge.mobile;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.ArrayList;
import java.util.List;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class SavedHosts {
    private static final String KEY = "hapticbridge.saved.hosts";
    private final SharedPreferences storage;

    SavedHosts(Context context) { storage = context.getSharedPreferences("paired_hosts", Context.MODE_PRIVATE); }

    static final class Host {
        final String id, address;
        Host(String id, String address) { this.id = id; this.address = address; }
    }

    synchronized List<Host> hosts() {
        List<Host> hosts = new ArrayList<>();
        for (String id : storage.getAll().keySet()) {
            try {
                String[] parts = read(id).split("/", -1);
                if (parts.length == 4) hosts.add(new Host(id, parts[1]));
            } catch (Exception unavailable) {
                // Retain the record so a temporary Keystore failure does not discard credentials.
            }
        }
        hosts.sort(java.util.Comparator.comparing(host -> host.address));
        return hosts;
    }

    synchronized void migrate() {
        for (Host host : hosts()) {
            if (!host.id.equals(host.address)) continue;
            try {
                String code = read(host.id);
                String id = identity(code);
                if (storage.contains(id)) remove(host.id);
                else save(host.address, code);
            }
            catch (Exception unavailable) { /* Retain the old record for the next launch. */ }
        }
    }

    synchronized void remove(String host) { storage.edit().remove(host).apply(); }

    synchronized void save(String host, String code) throws Exception {
        String id = identity(code);
        Cipher cipher = cipher();
        cipher.init(Cipher.ENCRYPT_MODE, getKey());
        cipher.updateAAD(id.getBytes(StandardCharsets.UTF_8));
        byte[] payload = cipher.doFinal(code.getBytes(StandardCharsets.UTF_8));
        storage.edit().remove(host).putString(id, Base64.encodeToString(cipher.getIV(), Base64.NO_WRAP) + "." +
                Base64.encodeToString(payload, Base64.NO_WRAP)).apply();
    }

    synchronized String read(String host) throws Exception {
        String record = storage.getString(host, null);
        if (record == null) return null;
        String[] parts = record.split("\\.", -1);
        if (parts.length != 2) throw new GeneralSecurityException("Invalid saved host record.");
        Cipher cipher = cipher();
        cipher.init(Cipher.DECRYPT_MODE, getKey(), new GCMParameterSpec(128, Base64.decode(parts[0], Base64.NO_WRAP)));
        cipher.updateAAD(host.getBytes(StandardCharsets.UTF_8));
        return new String(cipher.doFinal(Base64.decode(parts[1], Base64.NO_WRAP)), StandardCharsets.UTF_8);
    }

    private static String identity(String code) {
        return code.split("/", -1)[2].toLowerCase(java.util.Locale.ROOT);
    }

    private static Cipher cipher() throws GeneralSecurityException { return Cipher.getInstance("AES/GCM/NoPadding"); }

    private static SecretKey getKey() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        if (store.containsAlias(KEY)) return (SecretKey)store.getKey(KEY, null);
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        generator.init(new KeyGenParameterSpec.Builder(KEY, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build());
        return generator.generateKey();
    }
}
