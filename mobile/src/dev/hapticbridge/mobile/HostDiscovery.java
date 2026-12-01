package dev.hapticbridge.mobile;

import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;

final class HostDiscovery {
    static final class Host {
        final String address, name, fingerprint;
        Host(String address, String name, String fingerprint) {
            this.address = address; this.name = name; this.fingerprint = fingerprint;
        }
        @Override public String toString() { return name + " · " + address; }
    }

    static String locate(String fingerprint, String fallback) {
        try {
            return addressFor(scan(), fingerprint, fallback);
        } catch (IOException unavailable) {
            return fallback;
        }
    }

    static String addressFor(List<Host> hosts, String fingerprint, String fallback) {
        for (Host host : hosts)
            if (fingerprint.equalsIgnoreCase(host.fingerprint)) return host.address;
        return fallback;
    }

    static List<Host> scan() throws IOException {
        LinkedHashMap<String, Host> discovered = new LinkedHashMap<>();
        try (DatagramSocket socket = new DatagramSocket()) {
            socket.setBroadcast(true);
            socket.setSoTimeout(200);
            byte[] query = "HB DISCOVER".getBytes(StandardCharsets.US_ASCII);
            byte[] identified = "HB DISCOVER2".getBytes(StandardCharsets.US_ASCII);
            java.util.Enumeration<NetworkInterface> networks = NetworkInterface.getNetworkInterfaces();
            while (networks != null && networks.hasMoreElements()) {
                NetworkInterface network = networks.nextElement();
                for (java.net.InterfaceAddress address : network.getInterfaceAddresses()) {
                    if (address.getBroadcast() == null) continue;
                    try {
                        socket.send(new DatagramPacket(query, query.length, address.getBroadcast(), 37844));
                        socket.send(new DatagramPacket(identified, identified.length, address.getBroadcast(), 37844));
                    }
                    catch (IOException unavailable) { /* Continue scanning through usable interfaces. */ }
                }
            }
            long deadline = System.nanoTime() + 1_000_000_000L;
            byte[] bytes = new byte[128];
            while (System.nanoTime() < deadline && discovered.size() < 16) {
                DatagramPacket packet = new DatagramPacket(bytes, bytes.length);
                try { socket.receive(packet); } catch (SocketTimeoutException idle) { continue; }
                InetAddress source = packet.getAddress();
                if (!(source instanceof java.net.Inet4Address) ||
                        (!source.isSiteLocalAddress() && !source.isLinkLocalAddress())) continue;
                String message = new String(bytes, 0, packet.getLength(), StandardCharsets.UTF_8);
                String host = source.getHostAddress();
                if (message.matches("HB HERE2 [A-Fa-f0-9]{64} [A-Za-z0-9][A-Za-z0-9._-]{0,62}")) {
                    String[] parts = message.split(" ");
                    discovered.put(host, new Host(host, parts[3], parts[2].toLowerCase(java.util.Locale.ROOT)));
                } else if (message.matches("HB HERE [A-Za-z0-9][A-Za-z0-9._-]{0,62}")) {
                    discovered.putIfAbsent(host, new Host(host, message.substring(8), null));
                }
            }
        }
        return new ArrayList<>(discovered.values());
    }
}
