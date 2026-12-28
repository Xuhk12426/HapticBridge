package dev.hapticbridge.mobile;
public final class GameStreamLaunchTests {
    private static void check(boolean ok){if(!ok)throw new AssertionError("Game stream launch identity test");}
    public static void main(String[] args){
        GameStreamTicket request=new GameStreamTicket();
        String token=request.begin("game-a",7,10);
        check(request.peek("wrong",7,11)==null);
        check("game-a".equals(request.peek(token,7,11)));
        check("game-a".equals(request.take(token,7,12)));
        check(request.take(token,7,13)==null);
        String newToken=request.begin("game-b",8,15);
        check(request.peek(newToken,9,16)==null);
        check(request.peek(newToken,8,17)==null);
        String expired=request.begin("game-c",9,20);
        check(request.peek(expired,9,20+GameStreamTicket.TTL_NANOS+1)==null);
        String superseded=request.begin("game-d",9,30);
        String latest=request.begin("game-e",9,31);
        check(request.peek(superseded,9,32)==null && "game-e".equals(request.peek(latest,9,32)));
        String remap=request.begin("game-f",9,33,true);
        check(request.remapping(remap,9,34));
        check(!request.remapping(latest,9,34));
        check("game-f".equals(request.take(remap,9,35)));
        check(!request.remapping(remap,9,36));
        GameStreamBinding b=new GameStreamBinding("pc-A","cert-A",4,"app-uuid","Circuit");
        check(b.matches("PC-a","CERT-a",4,"app-uuid","Circuit"));
        check(!b.matches("pc-B","cert-A",4,"app-uuid","Circuit"));
        check(!b.matches("pc-A","cert-B",4,"app-uuid","Circuit"));
        check(!b.matches("pc-A","cert-A",5,"app-uuid","Circuit"));
        check(!b.matches("pc-A","cert-A",4,"new-uuid","Circuit"));
        check(!b.matches("pc-A","cert-A",4,"app-uuid","Renamed"));
        System.out.println("PASS one-shot launch tickets, stale generation/expiry/supersession and exact host/app mapping");
    }
}
