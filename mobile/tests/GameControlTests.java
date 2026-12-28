package dev.hapticbridge.mobile;

public final class GameControlTests {
    public static void main(String[] args) throws Exception {
        ControllerReports reports = new ControllerReports();
        if (reports.requestGameControl("steam-730", 35, true)) throw new AssertionError("No command before negotiation");
        reports.setGameControlProtocolSupported(true);
        if (!reports.requestGameControl("steam-730", 35, true)) throw new AssertionError("Negotiated command rejected");
        if (reports.requestGameControl("../outside", 35, true)) throw new AssertionError("Invalid identity accepted");
        if (reports.requestGameControl("steam-730", 101, true)) throw new AssertionError("Invalid strength accepted");
        reports.setGameControlProtocolSupported(false);
        if (reports.requestGameControl("steam-730", 35, true)) throw new AssertionError("Command accepted after disconnect");
        byte[] id="steam-730".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        byte[] title="Example".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        byte[] status="Ready".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        java.nio.ByteBuffer catalog=java.nio.ByteBuffer.allocate(2+1+4+id.length+title.length+status.length);
        catalog.putShort((short)(1+4+id.length+title.length+status.length)).put((byte)1)
                .put((byte)id.length).put((byte)title.length).put((byte)status.length).put((byte)1)
                .put(id).put(title).put(status);
        reports.acceptGameCatalog(catalog.array());
        if (reports.gameCatalog().size()!=1 || !reports.gameCatalog().get(0).launchEnabled ||
                !reports.gameCatalog().get(0).id.equals("steam-730")) throw new AssertionError("Catalog did not round trip");
        System.out.println("Companion game control capability and validation passed.");
    }
}
