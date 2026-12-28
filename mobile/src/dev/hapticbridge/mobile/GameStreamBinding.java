package dev.hapticbridge.mobile;

/** Exact match of an explicitly selected streaming app. No title-only or fuzzy matching. */
public final class GameStreamBinding {
    public final String hostUuid, certificatePin, appUuid, appName;
    public final int appId;
    public GameStreamBinding(String hostUuid,String certificatePin,int appId,String appUuid,String appName) {
        if(hostUuid==null || hostUuid.isEmpty() || hostUuid.length()>128 ||
                certificatePin==null || certificatePin.isEmpty() || certificatePin.length()>128 ||
                appId<=0 || appName==null || appName.trim().isEmpty() || appName.length()>512 ||
                appUuid!=null && appUuid.length()>128)
            throw new IllegalArgumentException("Incomplete streaming app identity");
        this.hostUuid=hostUuid; this.certificatePin=certificatePin; this.appId=appId;
        this.appUuid=appUuid==null?"":appUuid; this.appName=appName;
    }
    public boolean hostMatches(String uuid,String pin){
        return hostUuid.equalsIgnoreCase(uuid) && certificatePin.equalsIgnoreCase(pin);
    }
    public boolean matches(String uuid,String pin,int id,String appUuid,String name){
        return hostMatches(uuid,pin) && id==appId && this.appUuid.equals(appUuid==null?"":appUuid) && appName.equals(name);
    }
}
