package dev.hapticbridge.mobile;

public final class GameControlTests {
    public static void main(String[] args) throws Exception {
        ControllerReports reports = new ControllerReports();
        if (reports.requestGameControl("steam-730", 35, true)) throw new AssertionError("No command before negotiation");
        reports.setGameControlProtocolSupported(true);
        if (reports.requestGameControl("steam-730", 35, true)) throw new AssertionError("No command before catalog approval");
        byte[] id="steam-730".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        byte[] title="Example".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        byte[] status="Ready".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        java.nio.ByteBuffer catalog=java.nio.ByteBuffer.allocate(2+1+4+id.length+title.length+status.length);
        catalog.putShort((short)(1+4+id.length+title.length+status.length)).put((byte)1)
                .put((byte)id.length).put((byte)title.length).put((byte)status.length).put((byte)1)
                .put(id).put(title).put(status);
        reports.acceptGameCatalog(catalog.array(),true);
        if (!reports.gameCatalogTruncated() || reports.gameCatalog().size()!=1 || !reports.gameCatalog().get(0).launchEnabled ||
                !reports.gameCatalog().get(0).id.equals("steam-730")) throw new AssertionError("Catalog did not round trip");
        if (!reports.requestGameControl("steam-730", 35, true) || !reports.requestGameControl("steam-730", 0, false,true))
            throw new AssertionError("Approved command rejected");
        byte[] settings=reports.gameControlRequestForReport(), launch=reports.gameControlRequestForReport();
        if(settings==null || launch==null || settings[13+id.length]!=0 || launch[13+id.length]!=1)
            throw new AssertionError("Settings and launch must remain ordered");
        if (reports.requestGameControl("../outside", 35, true) || reports.requestGameControl("steam-730", 101, true) ||
            reports.requestGameControl("steam-999",35,true)) throw new AssertionError("Invalid request accepted");
        for(int i=0;i<8;i++)if(!reports.requestGameControl("steam-730",35,true))throw new AssertionError("Bounded queue not filled");
        if(reports.requestGameControl("steam-730",35,true))throw new AssertionError("Queue overflow not rejected");
        reports.acceptGameCatalog(new byte[]{0,1,0},false);
        if(reports.gameCatalogTruncated() || reports.gameControlRequestForReport()!=null ||
            reports.requestGameControl("steam-730",35,true))throw new AssertionError("Revocation did not clear pending commands");
        try {reports.acceptGameCatalog(new byte[]{0,7,1});throw new AssertionError("Truncated frame accepted");}
        catch(java.io.IOException expected){}
        reports.setGameControlProtocolSupported(false);
        if (reports.requestGameControl("steam-730", 35, true)) throw new AssertionError("Command accepted after disconnect");
        System.out.println("Companion game control capability, bounded queue, catalog truncation and revocation passed.");
    }
}
