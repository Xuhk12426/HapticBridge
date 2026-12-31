package dev.hapticbridge.mobile;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;

public final class AssociationTransferTests {
    private static final String UUID = "e44d8eab-3192-47d4-bfca-68c150f4f457";
    private static final String APOLLO_PIN = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    private static final String HAPTIC_PIN = "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789";

    public static void main(String[] args) throws Exception {
        AssociationTransfer.Transfer transfer = new AssociationTransfer.Transfer(UUID, APOLLO_PIN, HAPTIC_PIN);
        byte[] request = transfer.requestForReport();
        if (request == null || request.length != AssociationTransfer.REQUEST_BYTES ||
                request[0] != 'H' || request[1] != 'B' || request[2] != 'A' || request[3] != 'R' ||
                request[4] != 1 || request[5] != 1 ||
                !new String(request, 22, 36, StandardCharsets.US_ASCII).equals(UUID) ||
                !new String(request, 58, 64, StandardCharsets.US_ASCII).equals(APOLLO_PIN) ||
                transfer.requestForReport() != null)
            throw new AssertionError("Association request was not encoded once with the selected identity.");

        StringBuilder document = new StringBuilder("HBAP1\n");
        while (document.length() < 2300) document.append('A');
        byte[] bytes = document.toString().getBytes(StandardCharsets.US_ASCII);
        int offset = 0;
        while (offset < bytes.length) {
            int count = Math.min(AssociationTransfer.RESPONSE_CHUNK_BYTES, bytes.length - offset);
            byte[] response = response(transfer.id, 0, bytes.length, offset, bytes, count);
            boolean complete = transfer.acceptResponse(response);
            offset += count;
            if (complete != (offset == bytes.length)) throw new AssertionError("Association chunk completion was incorrect.");
        }
        AssociationTransfer.Result result = transfer.await(1, java.util.concurrent.TimeUnit.SECONDS);
        if (result.status != 0 || !document.toString().equals(result.proof))
            throw new AssertionError("Association chunks were not reassembled in order.");

        AssociationTransfer.Transfer wrongId = new AssociationTransfer.Transfer(UUID, APOLLO_PIN, HAPTIC_PIN);
        byte[] stale = response(transfer.id, 0, bytes.length, 0, bytes,
                Math.min(AssociationTransfer.RESPONSE_CHUNK_BYTES, bytes.length));
        try {
            wrongId.acceptResponse(stale);
            throw new AssertionError("A response for an old request ID was accepted.");
        } catch (IOException expected) { }

        AssociationTransfer.Transfer denied = new AssociationTransfer.Transfer(UUID, APOLLO_PIN, HAPTIC_PIN);
        byte[] error = response(denied.id, 3, 0, 0, new byte[0], 0);
        if (!denied.acceptResponse(error)) throw new AssertionError("A failure response was not completed.");
        if (denied.await(1, java.util.concurrent.TimeUnit.SECONDS).status != 3)
            throw new AssertionError("The Windows identity-mismatch status was lost.");

        ControllerReports reports = new ControllerReports();
        reports.setAssociationProtocolSupported(true);
        AssociationTransfer.Transfer cancelled = new AssociationTransfer.Transfer(UUID, APOLLO_PIN, HAPTIC_PIN);
        reports.requestAssociation(cancelled);
        AssociationTransfer.Transfer duplicate = new AssociationTransfer.Transfer(UUID, APOLLO_PIN, HAPTIC_PIN);
        if (reports.requestAssociation(duplicate) != cancelled)
            throw new AssertionError("A repeated request for the same host was not coalesced.");
        AssociationTransfer.Transfer different = new AssociationTransfer.Transfer(
                "9cf5d5ca-fbad-491e-a5ca-95f7c66c8c53", APOLLO_PIN, HAPTIC_PIN);
        try {
            reports.requestAssociation(different);
            throw new AssertionError("A different host replaced the active association request.");
        } catch (IOException expected) { }
        cancelled.requestForReport();
        reports.cancelAssociation(cancelled);
        AssociationTransfer.Transfer retry = new AssociationTransfer.Transfer(UUID, APOLLO_PIN, HAPTIC_PIN);
        reports.requestAssociation(retry);
        reports.acceptAssociationResponse(response(cancelled.id, 3, 0, 0, new byte[0], 0));
        reports.acceptAssociationResponse(response(retry.id, 5, 0, 0, new byte[0], 0));
        if (retry.await(1, java.util.concurrent.TimeUnit.SECONDS).status != 5)
            throw new AssertionError("A late cancelled response blocked a later retry.");

        ControllerReports interruptedReports = new ControllerReports();
        interruptedReports.setAssociationProtocolSupported(true);
        AssociationTransfer.Transfer interrupted = new AssociationTransfer.Transfer(UUID, APOLLO_PIN, HAPTIC_PIN);
        interruptedReports.requestAssociation(interrupted);
        interruptedReports.endAssociationConnection();
        try {
            interrupted.await(1, java.util.concurrent.TimeUnit.SECONDS);
            throw new AssertionError("A disconnected association request completed successfully.");
        } catch (IOException expected) { }
        ControllerReports stoppingReports = new ControllerReports();
        stoppingReports.startTransport();
        stoppingReports.setAssociationProtocolSupported(true);
        AssociationTransfer.Transfer stopping = new AssociationTransfer.Transfer(UUID, APOLLO_PIN, HAPTIC_PIN);
        stoppingReports.requestAssociation(stopping);
        stopping.requestForReport(); // may already be on TCP before stop
        stoppingReports.stopTransport();
        try { stopping.await(1, java.util.concurrent.TimeUnit.SECONDS); throw new AssertionError("Stop did not cancel association"); }
        catch (IOException expected) { }
        stoppingReports.acceptAssociationResponse(response(stopping.id, 3, 0, 0, new byte[0], 0));
        byte[] malformed = response(stopping.id, 3, 0, 0, new byte[0], 0); malformed[25] = 1;
        try { stoppingReports.acceptAssociationResponse(malformed); throw new AssertionError("Malformed canceled frame accepted"); }
        catch (IOException expected) { }
        try { stoppingReports.acceptAssociationResponse(response(different.id, 3, 0, 0, new byte[0], 0)); throw new AssertionError("Unmatched frame accepted"); }
        catch (IOException expected) { }
        try { stoppingReports.requestAssociation(new AssociationTransfer.Transfer(UUID, APOLLO_PIN, HAPTIC_PIN)); throw new AssertionError("New association during stop"); }
        catch (IOException expected) { }
        stoppingReports.startTransport();
        stoppingReports.setAssociationProtocolSupported(true);
        AssociationTransfer.Transfer restored = new AssociationTransfer.Transfer(UUID, APOLLO_PIN, HAPTIC_PIN);
        stoppingReports.requestAssociation(restored);
        stoppingReports.acceptAssociationResponse(response(restored.id, 5, 0, 0, new byte[0], 0));
        if (restored.await(1, java.util.concurrent.TimeUnit.SECONDS).status != 5)
            throw new AssertionError("Fresh association failed after stop");
        System.out.println("Association request, nonce, bounded chunks, and failure tests passed.");
    }

    private static byte[] response(byte[] id, int status, int total, int offset, byte[] proof, int length) {
        byte[] payload = new byte[960];
        ByteBuffer buffer = ByteBuffer.wrap(payload).order(ByteOrder.BIG_ENDIAN);
        buffer.put(new byte[]{'H','B','A','R'}).put((byte)status).put(id)
                .putShort((short)total).putShort((short)offset);
        if (length > 0) buffer.put(proof, offset, length);
        return payload;
    }
}
