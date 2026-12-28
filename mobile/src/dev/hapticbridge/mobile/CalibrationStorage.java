package dev.hapticbridge.mobile;

import android.content.Context;
import android.content.SharedPreferences;
import android.hardware.usb.UsbDevice;
import dev.kishilab.diagnostics.CalibrationCurve;
import dev.kishilab.diagnostics.CortexConfiguration;
import dev.kishilab.diagnostics.PerceptualCalibration;
import dev.kishilab.diagnostics.SensaHdProtocol;
import dev.kishilab.diagnostics.SensaPreviewTarget;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

/** Private local, versioned calibration records. No raw serial or feedback log. */
final class CalibrationStorage {
    private CalibrationStorage(){}
    static String key(Context context,UsbDevice device){
        if(device==null)return null;
        SensaHdProtocol.Mode mode=UsbController.sensaMode(device);
        SensaPreviewTarget preview=UsbController.previewTarget(device);
        String route=mode!=null?(UsbController.sensaUniversal(device)?"G:":"F:")+mode.name():
            preview!=null?"G:preview:"+preview.name():
            RenderingMode.selected==RenderingMode.V2?"E":null;
        if(route==null)return null;
        String serial=null;
        try{serial=device.getSerialNumber();}catch(SecurityException ignored){}
        String nativeConfig="";
        if(mode==null){
            CortexConfiguration c=StreamingService.nativeConfiguration(context);
            nativeConfig=":"+c.sensitivity.value+":"+c.masterVolume;
        }
        return identityKey(device.getVendorId(),device.getProductId(),device.getVersion(),route,nativeConfig,serial);
    }
    static String identityKey(int vendor,int product,String version,String route,String nativeConfig,String serial){
        String identity="v1:"+vendor+":"+product+":"+version+":"+route+nativeConfig+":"+(serial==null||serial.isEmpty()?"model":"serial:"+serial);
        try{
            byte[] bytes=MessageDigest.getInstance("SHA-256").digest(identity.getBytes(StandardCharsets.UTF_8));
            StringBuilder result=new StringBuilder(64);
            String hex="0123456789abcdef";
            for(byte b:bytes){result.append(hex.charAt((b&255)>>>4));result.append(hex.charAt(b&15));}
            return result.toString();
        }catch(java.security.NoSuchAlgorithmException impossible){return null;}
    }
    private static SharedPreferences prefs(Context c){return c.getSharedPreferences("controller_calibration_v1",Context.MODE_PRIVATE);}
    static CalibrationCurve load(Context c,String key){
        if(key==null)return null;
        try{return CalibrationCurve.decode(prefs(c).getString(key,null));}
        catch(RuntimeException invalid){return null;}
    }
    static CalibrationCurve forDevice(Context c,UsbDevice device){return load(c,key(c,device));}
    static String savedSummary(Context c,String key){
        CalibrationCurve curve=load(c,key);
        if(curve==null)return "";
        StringBuilder b=new StringBuilder();
        try{
            SharedPreferences p=prefs(c);
            String[] thresholds=p.getString(key+".threshold","").split(",");
            String[] locations=p.getString(key+".locations","").split(",");
            int[] hz={70,140,220};
            for(int side=0;side<2;side++){
                b.append(side==0?"Left grip":"Right grip").append(": ");
                for(int i=0;i<3;i++){
                    if(i>0)b.append(" · ");
                    int index=side*3+i;
                    b.append(hz[i]).append(" Hz ").append(curve.gain(side,i)).append("% output");
                    if(thresholds.length==6){
                        int threshold=Integer.parseInt(thresholds[index]);
                        if(threshold>=0&&threshold<=65)b.append(" (felt at ").append(threshold).append("%)");
                    }
                    if(locations.length==6){
                        PerceptualCalibration.Location location=PerceptualCalibration.Location.valueOf(locations[index]);
                        if(location!=PerceptualCalibration.Location.UNSURE)b.append(" · ").append(location.label);
                    }
                }
                b.append("\n");
            }
            if(p.contains(key+".locationConfirmed"))
                b.append("Location checks: ").append(p.getInt(key+".locationMatches",0)).append("/")
                    .append(p.getInt(key+".locationConfirmed",0)).append(" matched · ")
                    .append(p.getInt(key+".locationUncertain",0)).append(" uncertain");
        }catch(RuntimeException bad){return "Saved calibration is available; detailed feedback unavailable.";}
        return b.toString();
    }
    static boolean save(Context c,String key,PerceptualCalibration.Result result){
        if(key==null||result==null||!result.usable)return false;
        StringBuilder threshold=new StringBuilder(),locations=new StringBuilder();
        for(int side=0;side<2;side++)for(int band=0;band<3;band++){
            if(threshold.length()>0){threshold.append(',');locations.append(',');}
            locations.append(result.perceivedLocation(side,band).name());
            threshold.append(result.threshold(side,band));
        }
        return prefs(c).edit().putString(key,result.curve.encode())
            .putString(key+".threshold",threshold.toString())
            .putInt(key+".certain",result.confident)
            .putInt(key+".locationMatches",result.locationMatches).putInt(key+".locationConfirmed",result.locationConfirmed)
            .putInt(key+".locationUncertain",result.locationUncertain).putString(key+".locations",locations.toString()).commit();
    }
    static void clear(Context c,String key){
        if(key!=null)prefs(c).edit().remove(key).remove(key+".threshold").remove(key+".certain").remove(key+".locationMatches").remove(key+".locationConfirmed").remove(key+".locationUncertain").remove(key+".locations").apply();
    }
}
