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
    static boolean save(Context c,String key,PerceptualCalibration.Result result){
        if(key==null||result==null||!result.usable)return false;
        StringBuilder threshold=new StringBuilder();
        for(int side=0;side<2;side++)for(int band=0;band<3;band++){
            if(threshold.length()>0)threshold.append(',');
            threshold.append(result.threshold(side,band));
        }
        return prefs(c).edit().putString(key,result.curve.encode())
            .putString(key+".threshold",threshold.toString())
            .putInt(key+".certain",result.confident).commit();
    }
    static void clear(Context c,String key){
        if(key!=null)prefs(c).edit().remove(key).remove(key+".threshold").remove(key+".certain").apply();
    }
}
