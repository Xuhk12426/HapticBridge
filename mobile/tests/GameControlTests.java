package dev.hapticbridge.mobile;

public final class GameControlTests {
    public static void main(String[] args) throws Exception {
        ControllerReports reports = new ControllerReports();
        if (reports.requestGameControl("steam-730", 35, true)) throw new AssertionError("No command before negotiation");
        long firstEpoch=reports.gameControlEpoch();
        reports.setGameControlProtocolSupported(true);
        if(reports.gameCatalogReceived()) throw new AssertionError("Negotiation must not report a received catalog");
        try { reports.acceptGameCatalog(new byte[]{0,7,1}); throw new AssertionError("Truncated first catalog accepted"); }
        catch(java.io.IOException expected){}
        if(reports.gameCatalogReceived()) throw new AssertionError("Malformed catalog marked received");
        if(reports.gameControlEpoch()==firstEpoch)throw new AssertionError("Connection epoch did not change at negotiation");
        if (reports.requestGameControl("steam-730", 35, true)) throw new AssertionError("No command before catalog approval");
        byte[] id="steam-730".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        byte[] title="Example".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        byte[] status="Ready".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        java.nio.ByteBuffer catalog=java.nio.ByteBuffer.allocate(2+1+4+id.length+title.length+status.length);
        catalog.putShort((short)(1+4+id.length+title.length+status.length)).put((byte)1)
                .put((byte)id.length).put((byte)title.length).put((byte)status.length).put((byte)1)
                .put(id).put(title).put(status);
        reports.acceptGameCatalog(catalog.array(),true);
        if(!reports.gameCatalogReceived()) throw new AssertionError("Valid catalog not marked received");
        if (!reports.gameCatalogTruncated() || reports.gameCatalog().size()!=1 || !reports.gameCatalog().get(0).launchEnabled ||
                !reports.gameCatalog().get(0).id.equals("steam-730")) throw new AssertionError("Catalog did not round trip");
        if(reports.gameCatalog().get(0).currentStrength!=-1 || reports.gameCatalog().get(0).currentMode!=-1)
            throw new AssertionError("Legacy catalog must not invent settings");
        if (!reports.requestGameControl("steam-730", 35, true) || !reports.requestGameControl("steam-730", 0, false,true))
            throw new AssertionError("Approved command rejected");
        byte[] settings=reports.gameControlRequestForReport(), launch=reports.gameControlRequestForReport();
        if(settings==null || launch==null || settings[13+id.length]!=0 || launch[13+id.length]!=1)
            throw new AssertionError("Settings and launch must remain ordered");
        for(String wait:new String[]{WirelessReceiver.PROFILING_WAIT,WirelessReceiver.ADAPTER_WAIT}) {
            if (!reports.requestGameControl("steam-730", 0, false, true) ||
                !reports.requestGameControl("steam-730", 35, true))
                throw new AssertionError("Could not queue commands for busy-host race fixture");
            byte[] busyStatus=wait.getBytes(java.nio.charset.StandardCharsets.UTF_8);
            java.nio.ByteBuffer busy=java.nio.ByteBuffer.allocate(2+1+4+id.length+title.length+busyStatus.length);
            busy.putShort((short)(1+4+id.length+title.length+busyStatus.length)).put((byte)1)
                    .put((byte)id.length).put((byte)title.length).put((byte)busyStatus.length).put((byte)0)
                    .put(id).put(title).put(busyStatus);
            reports.acceptGameCatalog(busy.array());
            if (reports.gameControlRequestForReport()!=null || reports.requestGameControl("steam-730", 0, false, true) ||
                reports.requestGameControl("steam-730",35,true))
                throw new AssertionError("Busy host must revoke pending launch/settings and deny new ones");
            reports.acceptGameCatalog(catalog.array());
            if (!reports.requestGameControl("steam-730", 0, false, true) || reports.gameControlRequestForReport()==null)
                throw new AssertionError("Launch should recover after host job finishes");
        }
        // The authenticated writer may remain alive briefly solely to flush terminal telemetry.
        reports.acceptGameCatalog(catalog.array());
        if (!reports.requestGameControl("steam-730", 0, false, true) || !reports.requestGameControl("steam-730", 35, true))
            throw new AssertionError("Expected queued launch and settings");
        long stoppedEpoch = reports.gameControlEpoch();
        reports.stopTransport();
        if (reports.gameControlEpoch() == stoppedEpoch || reports.gameCatalogReceived() ||
                !reports.gameCatalog().isEmpty() || reports.gameControlRequestForReport() != null ||
                reports.requestGameControl("steam-730", 0, false, true))
            throw new AssertionError("Stopped transport retained remote game authority");
        reports.acceptGameCatalog(catalog.array());
        if (reports.gameCatalogReceived() || !reports.gameCatalog().isEmpty() ||
                reports.gameControlRequestForReport() != null) throw new AssertionError("Late catalog revived stopped transport");
        reports.startTransport();
        if (reports.requestGameControl("steam-730", 0, false, true)) throw new AssertionError("Stale authorization reused");
        reports.setGameControlProtocolSupported(true);
        reports.acceptGameCatalog(catalog.array());
        if (!reports.requestGameControl("steam-730", 0, false, true) || reports.gameControlRequestForReport()==null)
            throw new AssertionError("Fresh negotiated catalog did not restore authorized route");
        if (reports.requestGameControl("../outside", 35, true) || reports.requestGameControl("steam-730", 101, true) ||
            reports.requestGameControl("steam-999",35,true)) throw new AssertionError("Invalid request accepted");
        for(int i=0;i<8;i++)if(!reports.requestGameControl("steam-730",35,true))throw new AssertionError("Bounded queue not filled");
        if(reports.requestGameControl("steam-730",35,true))throw new AssertionError("Queue overflow not rejected");
        reports.acceptGameCatalog(new byte[]{0,1,0},false);
        if(!reports.gameCatalogReceived() || !reports.gameCatalog().isEmpty()) throw new AssertionError("Confirmed empty catalog confused with awaiting first catalog");
        if(reports.gameCatalogTruncated() || reports.gameControlRequestForReport()!=null ||
            reports.requestGameControl("steam-730",35,true))throw new AssertionError("Revocation did not clear pending commands");
        try {reports.acceptGameCatalog(new byte[]{0,7,1});throw new AssertionError("Truncated frame accepted");}
        catch(java.io.IOException expected){}
        reports.setGameControlProtocolSupported(true,true);
        java.nio.ByteBuffer v9=java.nio.ByteBuffer.allocate(2+1+6+id.length+title.length+status.length);
        v9.putShort((short)(1+6+id.length+title.length+status.length)).put((byte)1)
                .put((byte)id.length).put((byte)title.length).put((byte)status.length).put((byte)1)
                .put((byte)73).put((byte)2).put(id).put(title).put(status);
        reports.acceptGameCatalog(v9.array());
        if(reports.gameCatalog().get(0).currentStrength!=73||reports.gameCatalog().get(0).currentMode!=2)
            throw new AssertionError("Version nine current settings missing");
        byte[] invalid=v9.array().clone();invalid[7]=(byte)101;
        try{reports.acceptGameCatalog(invalid);throw new AssertionError("Invalid strength accepted");}
        catch(java.io.IOException expected){}
        byte[] unknown=v9.array().clone();unknown[7]=(byte)255;unknown[8]=(byte)255;
        reports.acceptGameCatalog(unknown);
        if(reports.gameCatalog().get(0).currentStrength!=-1||reports.gameCatalog().get(0).currentMode!=-1)
            throw new AssertionError("Unknown current settings fabricated");
        reports.setGameControlProtocolSupported(true,false);
        if(!reports.gameCatalog().isEmpty() || reports.gameCatalogReceived())throw new AssertionError("Protocol downgrade must clear prior catalog and receipt state");
        reports.acceptGameCatalog(catalog.array());
        if(reports.gameCatalog().get(0).currentStrength!=-1)throw new AssertionError("Old host did not remain unknown");
        long beforeDisconnect=reports.gameControlEpoch();
        GameStreamTicket staleStream=new GameStreamTicket();
        String staleToken=staleStream.begin("steam-730",beforeDisconnect,10);
        reports.setGameControlProtocolSupported(false);
        if (reports.gameCatalogReceived()) throw new AssertionError("Catalog receipt state survived disconnect");
        if(staleStream.peek(staleToken,reports.gameControlEpoch(),11)!=null)
            throw new AssertionError("Old stream ticket survived disconnect");
        if (reports.requestGameControl("steam-730", 35, true)) throw new AssertionError("Command accepted after disconnect");
        System.out.println("Companion game control capability, bounded queue, catalog truncation, v8/v9 settings validation, downgrade and revocation passed.");
    }
}
