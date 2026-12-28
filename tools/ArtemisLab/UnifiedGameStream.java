package dev.hapticbridge.mobile;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.widget.Toast;
import androidx.appcompat.app.AlertDialog;
import com.limelight.binding.PlatformBinding;
import com.limelight.computers.ComputerManagerService;
import com.limelight.nvstream.http.ComputerDetails;
import com.limelight.nvstream.http.NvApp;
import com.limelight.nvstream.http.NvHTTP;
import com.limelight.nvstream.http.PairingManager;
import com.limelight.preferences.PreferenceConfiguration;
import com.limelight.utils.ServerHelper;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

/** Unified launch is a thin bridge to the original Artemis ServerHelper and signed
 * HostAssociation, never a second launcher or a title-based automatic mapping. */
public final class UnifiedGameStream {
    private static final AtomicBoolean busy = new AtomicBoolean();
    private UnifiedGameStream(){}

    public static GameStreamBinding mapping(Context context,String token) {
        String id=RemoteGameHaptics.streamGame(token);
        if(RemoteGameHaptics.remapping(token)) return null;
        return mappingForGame(context,id);
    }
    private static GameStreamBinding mappingForGame(Context context,String id) {
        String key=key(id);
        if(key==null) return null;
        try {
            String json=preferences(context).getString(key,null);
            if(json==null)return null;
            JSONObject j=new JSONObject(json);
            return new GameStreamBinding(j.getString("host"),j.getString("cert"),j.getInt("appId"),
                    j.getString("appUuid"),j.getString("appName"));
        }catch(Exception bad){return null;}
    }
    private static SharedPreferences preferences(Context c){return c.getSharedPreferences("hb_stream_bindings",Context.MODE_PRIVATE);}
    private static String key(String id) {
        String pin=StreamingService.authenticatedHostPin();
        return id==null||pin==null?null:pin+"_"+id;
    }
    private static String cert(ComputerDetails pc) {
        try { return AssociationProof.pin(pc.serverCert); }catch(Exception x){return null;}
    }
    public static boolean hostCandidate(String token,ComputerDetails pc) {
        return RemoteGameHaptics.streamGame(token)!=null && pc!=null &&
            pc.state==ComputerDetails.State.ONLINE && pc.pairState==PairingManager.PairState.PAIRED &&
            pc.activeAddress!=null && pc.httpsPort>0 && pc.serverCert!=null;
    }
    public static boolean eligible(Context c,String token,ComputerDetails pc) {
        return hostCandidate(token,pc) && HostAssociation.launchError(c,pc.uuid,pc.serverCert)==null;
    }
    public static void verifySelectedHost(Activity a,String token,ComputerDetails pc,Runnable verified) {
        if(!hostCandidate(token,pc)){message(a,"Choose an online, paired Apollo host.");return;}
        ArtemisSession.verifyHost(a,pc.uuid,pc.serverCert,()->{
            if(eligible(a,token,pc))verified.run();
        });
    }
    public static boolean mappedHost(Context c,String token,ComputerDetails pc){
        GameStreamBinding b=mapping(c,token);
        return b!=null && eligible(c,token,pc) && b.hostMatches(pc.uuid,cert(pc));
    }
    /** For existing Artemis app context menus, never show settings for an unlinked
     * or ambiguous entry, or for an Apollo host not bound to the active PC. */
    public static String mappedGame(Context context,ComputerDetails pc,NvApp app) {
        if(pc==null||app==null||!RemoteGameHaptics.ready()||
            HostAssociation.launchError(context,pc.uuid,pc.serverCert)!=null) return null;
        String match=null;
        for(RemoteGameHaptics.Entry e:RemoteGameHaptics.catalog()){
            GameStreamBinding b=mappingForGame(context,e.id);
            if(b!=null && b.matches(pc.uuid,cert(pc),app.getAppId(),app.getAppUUID(),app.getAppName())){
                if(match!=null)return null;
                match=e.id;
            }
        }
        return match;
    }
    public static String selectedGameTitle(String token) {
        String id=RemoteGameHaptics.streamGame(token);
        if(id==null)return "";
        for(RemoteGameHaptics.Entry e:RemoteGameHaptics.catalog())if(e.id.equals(id))return e.title;
        return "";
    }
    public static void linkAndLaunch(Activity a,String token,ComputerDetails pc,NvApp app,
            ComputerManagerService.ComputerManagerBinder binder) {
        if(!eligible(a,token,pc)||app==null||NvApp.REMOTE_INPUT_UUID.equals(app.getAppUUID())){
            message(a,"Connect and verify this Apollo host first. Use the existing Artemis library if needed.");return;
        }
        GameStreamBinding candidate;
        try {candidate=new GameStreamBinding(pc.uuid,cert(pc),app.getAppId(),app.getAppUUID(),app.getAppName());}
        catch(IllegalArgumentException bad){message(a,"This app cannot be linked.");return;}
        new AlertDialog.Builder(a)
            .setTitle("Link streaming app")
            .setMessage("Link "+selectedGameTitle(token)+" to "+app.getAppName()+
                " on "+pc.name+" and start Remote play? Choose the Apollo entry that launches this game. "
                +"A Desktop entry only opens the desktop stream; HapticBridge never sends a second game launch. "
                +"You can change the link from the PC game detail.")
            .setPositiveButton("Link and stream",(d,w)->verifyAndStart(a,token,pc,binder,candidate,true))
            .setNegativeButton("Cancel",null).show();
    }
    public static void launchMapped(Activity a,String token,ComputerDetails pc,
            ComputerManagerService.ComputerManagerBinder binder) {
        GameStreamBinding b=mapping(a,token);
        if(b==null || !mappedHost(a,token,pc)){message(a,"No verified stream link. Use Link streaming app.");return;}
        verifyAndStart(a,token,pc,binder,b,false);
    }
    private static void verifyAndStart(Activity a,String token,ComputerDetails pc,
            ComputerManagerService.ComputerManagerBinder binder,GameStreamBinding binding,boolean save){
        if(ArtemisSession.playing()){message(a,"A HapticBridge stream is already active. Return to it before launching.");return;}
        if(binder==null||!eligible(a,token,pc)||!binding.hostMatches(pc.uuid,cert(pc))){message(a,"PC association changed.");return;}
        if(!busy.compareAndSet(false,true)){message(a,"A streaming check is already running.");return;}
        final String original=RemoteGameHaptics.streamGame(token);
        final String originalKey=key(original);
        new Thread(()->{
            try{
                // Use the pinned, existing Artemis HTTPS connection, not cached artwork or a
                // name match. Re-check current server identity, pairing, running app and catalog.
                NvHTTP http=new NvHTTP(ServerHelper.getCurrentAddressFromComputer(pc),pc.httpsPort,
                    binder.getUniqueId(),pc.serverCert,PlatformBinding.getCryptoProvider(a));
                http.requireHapticBridgePinnedCertificate();
                ComputerDetails fresh=http.getComputerDetails(true);
                if(!binding.hostMatches(fresh.uuid,cert(pc))||fresh.pairState!=PairingManager.PairState.PAIRED)
                    throw new IllegalStateException("The streaming host identity or pairing changed.");
                NvApp found=null;
                for(NvApp app:http.getAppList()){
                    if(binding.matches(fresh.uuid,cert(pc),app.getAppId(),app.getAppUUID(),app.getAppName())){
                        if(found!=null)throw new IllegalStateException("Ambiguous streaming app identity.");
                        found=app;
                    }
                }
                if(found==null||NvApp.REMOTE_INPUT_UUID.equals(found.getAppUUID()))
                    throw new IllegalStateException("Linked app changed or is unavailable. Link it again.");
                if(fresh.runningGameId!=0 && (fresh.runningGameId!=found.getAppId() ||
                    (fresh.runningGameUUID!=null && !fresh.runningGameUUID.isEmpty() &&
                     found.getAppUUID()!=null && !found.getAppUUID().isEmpty() &&
                     !fresh.runningGameUUID.equals(found.getAppUUID()))))
                    throw new IllegalStateException("Another app is running. Resume or stop it in the Artemis library first.");
                PreferenceConfiguration config=PreferenceConfiguration.readPreferences(a);
                if(config.useVirtualDisplay && !(fresh.vDisplaySupported&&fresh.vDisplayDriverReady))
                    throw new IllegalStateException("Virtual display confirmation is required. Open the Artemis library to continue.");
                NvApp selected=found;
                JSONObject json=new JSONObject().put("host",binding.hostUuid).put("cert",binding.certificatePin)
                    .put("appId",binding.appId).put("appUuid",binding.appUuid).put("appName",binding.appName);
                a.runOnUiThread(()->{
                    try {
                        if(a.isFinishing()||a.isDestroyed()||ArtemisSession.playing()||originalKey==null||!originalKey.equals(key(original))
                            ||!eligible(a,token,pc)||!RemoteGameHaptics.consumeStream(token)){
                            message(a,"Connection or game approval changed. Retry from Play.");return;
                        }
                        if(save)preferences(a).edit().putString(originalKey,json.toString()).apply();
                        a.getIntent().removeExtra(RemoteGameHaptics.STREAM_GAME_EXTRA);
                        // One launch only. The original ServerHelper is patched to invoke
                        // ArtemisSession.launch, which verifies the host association again.
                        ServerHelper.doStart(a,selected,pc,binder,config.useVirtualDisplay);
                    }catch(Exception bad){message(a,"Could not start Remote play. Open Artemis to retry.");}
                    finally {busy.set(false);}
                });
            }catch(Exception bad){
                busy.set(false);
                // Do not expose private network addresses or certificate data in user-facing messages.
                message(a,bad instanceof IllegalStateException?bad.getMessage():
                    "Could not verify the live Apollo app list. Check the host and retry.");
            }
        },"hb-unified-stream-check").start();
    }
    private static void message(Activity a,String s){
        a.runOnUiThread(()->{if(!a.isDestroyed()&&!a.isFinishing())Toast.makeText(a,s,Toast.LENGTH_LONG).show();});
    }
}
