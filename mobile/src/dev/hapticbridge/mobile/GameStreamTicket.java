package dev.hapticbridge.mobile;

/** In-process, one-shot, short-lived user gesture bound to the controller catalog epoch.
 * Intents carry an opaque token, never permission to launch an arbitrary game or host. */
final class GameStreamTicket {
    static final long TTL_NANOS = 120_000_000_000L;
    private String token, game;
    private long epoch, created;
    private boolean remap;
    synchronized String begin(String gameId,long generation,long now) { return begin(gameId,generation,now,false); }
    synchronized String begin(String gameId,long generation,long now,boolean remap) {
        token=java.util.UUID.randomUUID().toString(); game=gameId; epoch=generation; created=now; this.remap=remap;
        return token;
    }
    synchronized String peek(String candidate,long generation,long now) {
        if(token==null || candidate==null || !token.equals(candidate))return null;
        if(generation!=epoch || now-created<0 || now-created>TTL_NANOS){clear();return null;}
        return game;
    }
    synchronized String take(String candidate,long generation,long now) {
        String result=peek(candidate,generation,now);
        if(result!=null) clear();
        return result;
    }
    synchronized boolean remapping(String candidate,long generation,long now){return peek(candidate,generation,now)!=null && remap;}
    private void clear(){token=null;game=null;remap=false;}
}
