package dev.hapticbridge.mobile;

import java.io.DataInputStream;
import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.Locale;
import java.util.function.Consumer;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/** Presents the out-of-band comparison code before accepting this Windows identity. */
final class PinPairing implements AutoCloseable {
    private final Socket socket = new Socket();

    String pair(String host, String phoneName, Consumer<String> display) throws IOException {
        return pair(WirelessReceiver.localAddress(host), 37843, phoneName, display);
    }

    String pair(InetAddress host, int port, Consumer<String> display) throws IOException {
        return pair(host, port, null, display);
    }

    String pair(InetAddress host, int port, String phoneName, Consumer<String> display) throws IOException {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            SSLContext context = SSLContext.getInstance("TLS");
            context.init(null, new TrustManager[]{new X509TrustManager() {
                @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
                @Override public void checkClientTrusted(X509Certificate[] certificates, String type) throws CertificateException {
                    throw new CertificateException("Unexpected client certificate.");
                }
                @Override public void checkServerTrusted(X509Certificate[] certificates, String type) throws CertificateException {
                    if (certificates == null || certificates.length != 1) throw new CertificateException("Expected one Windows certificate.");
                    certificates[0].checkValidity();
                }
            }}, null);
            socket.connect(new InetSocketAddress(host, port), 5000);
            socket.setSoTimeout(10000);
            try (SSLSocket tls = (SSLSocket)context.getSocketFactory().createSocket(socket, host.getHostAddress(), port, false)) {
                tls.setEnabledProtocols(new String[]{"TLSv1.2"});
                tls.startHandshake();
                byte[] fingerprint = digest.digest(tls.getSession().getPeerCertificates()[0].getEncoded());
                byte[] phone = new byte[32];
                new SecureRandom().nextBytes(phone);
                java.io.OutputStream out = tls.getOutputStream();
                String version = phoneName == null ? "v1" : "v2";
                out.write(digest.digest(("HapticBridge PIN pairing " + version).getBytes(StandardCharsets.US_ASCII)));
                byte[] label = phoneName == null ? new byte[0] : phoneLabel(phoneName);
                out.write(label);
                out.write(digest.digest(phone));
                out.flush();
                DataInputStream in = new DataInputStream(tls.getInputStream());
                if (in.readInt() != 0x4842504e)
                    throw new IOException("Windows is not accepting pairing requests. Check that HapticBridge is running and retry.");
                byte[] windows = new byte[32];
                in.readFully(windows);
                out.write(phone);
                out.flush();
                digest.update(phone);
                digest.update(windows);
                digest.update(fingerprint);
                long comparison = ByteBuffer.wrap(digest.digest(label)).getInt() & 0xffffffffL;
                display.accept(String.format(Locale.ROOT, "%06d", comparison % 1_000_000));
                tls.setSoTimeout(125000);
                if (in.readInt() != 0x48424f4b) throw new IOException("Windows did not confirm the PIN.");
                byte[] token = new byte[32];
                try {
                    in.readFully(token);
                    return "HB3/" + host.getHostAddress() + "/" + hex(fingerprint) + "/" + hex(token);
                } finally { Arrays.fill(token, (byte)0); }
            }
        } catch (GeneralSecurityException error) {
            throw new IOException("Could not start secure PIN pairing.", error);
        }
    }

    private static byte[] phoneLabel(String name) {
        String plain = name.replaceAll("[^ -~]", "?").trim();
        if (plain.isEmpty()) plain = "Mobile phone";
        byte[] text = plain.substring(0, Math.min(32, plain.length())).getBytes(StandardCharsets.US_ASCII);
        byte[] label = new byte[33];
        label[0] = (byte)text.length;
        System.arraycopy(text, 0, label, 1, text.length);
        return label;
    }

    private static String hex(byte[] bytes) {
        StringBuilder text = new StringBuilder(bytes.length * 2);
        for (byte value : bytes) text.append(Character.forDigit((value & 255) >> 4, 16))
                .append(Character.forDigit(value & 15, 16));
        return text.toString();
    }

    @Override public void close() {
        try { socket.close(); } catch (IOException ignored) { }
    }
}
