package dev.hapticbridge.mobile;

import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import java.util.HashMap;
import java.util.Map;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.assertNotEquals;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 33)
public class CompanionPreferencesTest {
    @Test public void analogReleaseOverridesSyntheticTriggerKeys() throws Exception {
        ControllerReports reports = new ControllerReports();
        KishiInput input = new KishiInput(reports);
        for (String field : new String[]{"deviceId", "analogLeft", "analogRight"}) {
            java.lang.reflect.Field value = KishiInput.class.getDeclaredField(field);
            value.setAccessible(true);
            if (field.equals("deviceId")) value.setInt(input, 17);
            else value.setBoolean(input, true);
        }
        for (int key : new int[]{104,105})
            input.key(new android.view.KeyEvent(0, 1, 0, key, 0, 0, 17, 0));
        assertEquals(0, reports.physicalState().buttons);
        for (int value = 0; value <= 255; value++) {
            android.view.MotionEvent.PointerCoords axes = new android.view.MotionEvent.PointerCoords();
            axes.setAxisValue(android.view.MotionEvent.AXIS_BRAKE, value / 255f);
            axes.setAxisValue(android.view.MotionEvent.AXIS_GAS, (255-value) / 255f);
            android.view.MotionEvent.PointerProperties pointer = new android.view.MotionEvent.PointerProperties();
            pointer.id = 0;
            android.view.MotionEvent event = android.view.MotionEvent.obtain(0,1,2,1,
                    new android.view.MotionEvent.PointerProperties[]{pointer},
                    new android.view.MotionEvent.PointerCoords[]{axes},0,0,1,1,17,0,
                    android.view.InputDevice.SOURCE_JOYSTICK,0);
            input.motion(event);
            event.recycle();
            assertEquals(value, reports.physicalState().lt);
            assertEquals(255-value, reports.physicalState().rt);
        }
    }

    @Test public void gamepadKeysSurviveMotionAndReleaseTogether() throws Exception {
        ControllerReports reports = new ControllerReports();
        KishiInput input = new KishiInput(reports);
        java.lang.reflect.Field id = KishiInput.class.getDeclaredField("deviceId");
        id.setAccessible(true);
        id.setInt(input, 17);
        reports.setGameplayMotion(true);
        int[] keys = {99,96,97,100,102,103,104,105,109,108,106,107};
        for (int action = 0; action <= 1; action++) {
            for (int i = 0; i < keys.length; i++) {
                input.key(new android.view.KeyEvent(0, 1, action, keys[i], 0, 0, 17, 0));
                int mask = (32 << i) - 16;
                assertEquals(action == 0 ? mask : 0xfff0 ^ mask, reports.physicalState().buttons);
            }
            assertEquals(action == 0 ? 255 : 0, reports.physicalState().lt);
            assertEquals(action == 0 ? 255 : 0, reports.physicalState().rt);
        }
        input.refresh(false);
        assertFalse(reports.physicalState().attached);
    }

    @Test public void independentSignedPeaksResetAfterEachSample() {
        dev.kishilab.diagnostics.PcmPlayback.takePeaks();
        dev.kishilab.diagnostics.PcmPlayback.recordSignal(new short[]{-32768, 0, 123, -456}, 0, 4);
        dev.kishilab.diagnostics.PcmPlayback.recordSignal(new short[]{1, 1024}, 0, 2);
        assertEquals((32768L << 32) | 1024L, dev.kishilab.diagnostics.PcmPlayback.takePeaks());
        assertEquals(0L, dev.kishilab.diagnostics.PcmPlayback.takePeaks());
    }

    @Test public void preparationTimeoutAndCancelDoNotLeakIntoNextMode() {
        CompanionNavigation nav = new CompanionNavigation();
        for (int i = 0; i < 50; i++) {
            nav.showController(100);
            assertFalse(nav.timedOut(10099));
            assertEquals(true, nav.timedOut(10100));
            nav.showDashboard();
            assertFalse(nav.complete(10101, true));
            nav.showController(11000);
            assertEquals(true, nav.complete(13000, true));
            assertEquals(CompanionNavigation.Screen.CONTROLLER, nav.target(true,true));
            nav.showDashboard();
        }
    }

    @Test public void calibratedPerceptionPersistsPerControllerProfile() {
        Activity activity=Robolectric.buildActivity(Activity.class).setup().get();
        dev.kishilab.diagnostics.PerceptualCalibration.Session session=new dev.kishilab.diagnostics.PerceptualCalibration.Session(19);
        dev.kishilab.diagnostics.PerceptualCalibration.Trial trial;
        while((trial=session.next())!=null){
            int rating=trial.silent()||trial.level<20?0:trial.level<40?1:trial.level<65?2:3;
            dev.kishilab.diagnostics.PerceptualCalibration.Location location=rating==0?
                dev.kishilab.diagnostics.PerceptualCalibration.Location.NONE:
                trial.grip==dev.kishilab.diagnostics.PerceptualCalibration.Grip.LEFT?
                dev.kishilab.diagnostics.PerceptualCalibration.Location.LEFT_STICK:
                trial.grip==dev.kishilab.diagnostics.PerceptualCalibration.Grip.RIGHT?
                dev.kishilab.diagnostics.PerceptualCalibration.Location.BUTTON_A:
                dev.kishilab.diagnostics.PerceptualCalibration.Location.BOTH;
            session.answer(trial.id,rating,location,dev.kishilab.diagnostics.PerceptualCalibration.Confidence.CERTAIN,
                dev.kishilab.diagnostics.PerceptualCalibration.Confidence.CERTAIN);
        }
        String profileE=CalibrationStorage.identityKey(0x1532,7,"1","E",":1:100","device");
        String profileG=CalibrationStorage.identityKey(0x1532,7,"1","G:preview:V2",":1:100","device");
        assertEquals(true,CalibrationStorage.save(activity,profileE,session.result()));
        assertEquals(null,CalibrationStorage.load(activity,profileG));
        assertEquals(true,CalibrationStorage.savedSummary(activity,profileE).contains("A button"));
        assertEquals(true,CalibrationStorage.savedSummary(activity,profileE).contains("Left stick"));
        assertEquals(true,CalibrationStorage.save(activity,profileG,session.result()));
        CalibrationStorage.clear(activity,profileE);
        assertEquals(null,CalibrationStorage.load(activity,profileE));
        assertEquals(true,CalibrationStorage.load(activity,profileG)!=null);
        CalibrationStorage.clear(activity,profileG);
    }

    @Test @org.robolectric.annotation.GraphicsMode(org.robolectric.annotation.GraphicsMode.Mode.NATIVE)
    public void kishiSchematicDrawsAndMarksActualLocation() throws Exception {
        Activity activity=Robolectric.buildActivity(Activity.class).setup().get();
        KishiControllerDrawing drawing=new KishiControllerDrawing(activity);
        drawing.measure(android.view.View.MeasureSpec.makeMeasureSpec(1000,android.view.View.MeasureSpec.EXACTLY),
            android.view.View.MeasureSpec.makeMeasureSpec(400,android.view.View.MeasureSpec.EXACTLY));
        drawing.layout(0,0,1000,400);
        final java.util.concurrent.atomic.AtomicReference<dev.kishilab.diagnostics.PerceptualCalibration.Location> selected=new java.util.concurrent.atomic.AtomicReference<>();
        android.graphics.Bitmap bitmap=android.graphics.Bitmap.createBitmap(1000,400,android.graphics.Bitmap.Config.ARGB_8888);
        drawing.draw(new android.graphics.Canvas(bitmap));
        String capture=System.getenv("HB_CALIBRATION_CAPTURE");
        if(capture!=null&&!capture.isEmpty())try(java.io.OutputStream out=new java.io.FileOutputStream(capture+".main.png")){
            assertEquals(true,bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG,100,out));
        }
        drawing.onLocation(selected::set);
        // Same native geometry used in the Android popup; centered 96% scale.
        float x=20+.88f*960,y=8+.42f*384;
        android.view.MotionEvent down=android.view.MotionEvent.obtain(0,0,android.view.MotionEvent.ACTION_DOWN,x,y,0);
        android.view.MotionEvent up=android.view.MotionEvent.obtain(0,10,android.view.MotionEvent.ACTION_UP,x,y,0);
        try{assertEquals(true,drawing.onTouchEvent(down));assertEquals(true,drawing.onTouchEvent(up));}
        finally{down.recycle();up.recycle();}
        assertEquals(dev.kishilab.diagnostics.PerceptualCalibration.Location.BUTTON_A,selected.get());
        drawing.draw(new android.graphics.Canvas(bitmap));
        assertEquals(0xff83b5fc,bitmap.getPixel(Math.round(x),Math.round(y)));
        if(capture!=null&&!capture.isEmpty())try(java.io.OutputStream out=new java.io.FileOutputStream(capture)){
            assertEquals(true,bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG,100,out));
        }
        bitmap.recycle();
    }

    @Test @org.robolectric.annotation.GraphicsMode(org.robolectric.annotation.GraphicsMode.Mode.NATIVE)
    public void curvedShouldersShowIndependentTriggerAndBumperInputs() throws Exception {
        Activity activity=Robolectric.buildActivity(Activity.class).setup().get();
        KishiControllerDrawing drawing=new KishiControllerDrawing(activity);
        drawing.measure(android.view.View.MeasureSpec.makeMeasureSpec(1000,android.view.View.MeasureSpec.EXACTLY),
            android.view.View.MeasureSpec.makeMeasureSpec(400,android.view.View.MeasureSpec.EXACTLY));
        drawing.layout(0,0,1000,400);
        android.graphics.Bitmap bitmap=android.graphics.Bitmap.createBitmap(1000,400,android.graphics.Bitmap.Config.ARGB_8888);
        drawing.draw(new android.graphics.Canvas(bitmap));
        captureCalibration(bitmap,".shoulders-main.png");
        int leftTrigger=shoulderPixel(bitmap,64,15),rightTrigger=shoulderPixel(bitmap,936,15);
        int leftBumper=shoulderPixel(bitmap,64,36),rightBumper=shoulderPixel(bitmap,936,36);
        assertEquals(leftTrigger,rightTrigger);assertEquals(leftBumper,rightBumper);
        // The trigger protrudes above the main grip shell, not an inset bar.
        assertNotEquals(0,android.graphics.Color.alpha(leftTrigger));
        assertEquals(0,android.graphics.Color.alpha(shoulderPixel(bitmap,200,15)));
        assertEquals(0,android.graphics.Color.alpha(shoulderPixel(bitmap,800,15)));
        assertNotEquals(0,android.graphics.Color.alpha(shoulderPixel(bitmap,200,60)));
        drawing.display(new ControllerReports.State(true,0x200,8,128,128,128,128,255,0));
        drawing.draw(new android.graphics.Canvas(bitmap));
        assertEquals(0xff83b5fc,shoulderPixel(bitmap,64,15));
        assertEquals(rightTrigger,shoulderPixel(bitmap,936,15));
        assertEquals(leftBumper,shoulderPixel(bitmap,64,36));
        assertEquals(0xff83b5fc,shoulderPixel(bitmap,936,36));
        captureCalibration(bitmap,".shoulders-active.png");
        drawing.display(new ControllerReports.State(true,0x100,8,128,128,128,128,0,255));
        drawing.draw(new android.graphics.Canvas(bitmap));
        assertEquals(leftTrigger,shoulderPixel(bitmap,64,15));
        assertEquals(0xff83b5fc,shoulderPixel(bitmap,936,15));
        assertEquals(0xff83b5fc,shoulderPixel(bitmap,64,36));
        assertEquals(rightBumper,shoulderPixel(bitmap,936,36));
        drawing.display(new ControllerReports.State(true,0,8,128,128,128,128,128,0));
        drawing.draw(new android.graphics.Canvas(bitmap));
        assertEquals(0xff83b5fc,shoulderPixel(bitmap,64,15));
        assertNotEquals(0xff83b5fc,shoulderPixel(bitmap,130,15));
        bitmap.recycle();
    }
    private static int shoulderPixel(android.graphics.Bitmap bitmap,float x,float y){
        return bitmap.getPixel(Math.round(20+x*.96f),Math.round(8+y*.96f));
    }

    @Test @org.robolectric.annotation.GraphicsMode(org.robolectric.annotation.GraphicsMode.Mode.NATIVE)
    public void calibrationGripAndPreciseZoneDrawingsStayIndependent() throws Exception {
        Activity activity=Robolectric.buildActivity(Activity.class).setup().get();
        KishiControllerDrawing drawing=new KishiControllerDrawing(activity);
        drawing.measure(android.view.View.MeasureSpec.makeMeasureSpec(1000,android.view.View.MeasureSpec.EXACTLY),
            android.view.View.MeasureSpec.makeMeasureSpec(400,android.view.View.MeasureSpec.EXACTLY));
        drawing.layout(0,0,1000,400);
        java.util.concurrent.atomic.AtomicReference<dev.kishilab.diagnostics.PerceptualCalibration.Grip> grip=new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicReference<dev.kishilab.diagnostics.PerceptualCalibration.Location> zone=new java.util.concurrent.atomic.AtomicReference<>();
        drawing.onGrip(grip::set);
        android.graphics.Bitmap bitmap=android.graphics.Bitmap.createBitmap(1000,400,android.graphics.Bitmap.Config.ARGB_8888);
        drawing.draw(new android.graphics.Canvas(bitmap));
        int leftBefore=bitmap.getPixel(65,280),rightBefore=bitmap.getPixel(935,280);
        assertEquals(leftBefore,rightBefore);
        assertEquals(android.graphics.Color.red(leftBefore),android.graphics.Color.blue(leftBefore));
        captureCalibration(bitmap,".grip-neutral.png");
        tapCalibration(drawing,.12f,.5f);
        assertEquals(dev.kishilab.diagnostics.PerceptualCalibration.Grip.LEFT,grip.get());
        drawing.draw(new android.graphics.Canvas(bitmap));
        int leftAfter=bitmap.getPixel(65,280),rightAfter=bitmap.getPixel(935,280);
        assertFalse(leftBefore==leftAfter);
        assertEquals(rightBefore,rightAfter);
        captureCalibration(bitmap,".grip-selected.png");
        drawing.onZones(zone::set);
        drawing.selectZone(grip.get(),null);
        tapCalibration(drawing,.868f,.50f);
        assertEquals(null,zone.get());
        tapCalibration(drawing,.132f,.50f);
        assertEquals(dev.kishilab.diagnostics.PerceptualCalibration.Location.LEFT_CENTER,zone.get());
        drawing.draw(new android.graphics.Canvas(bitmap));
        // Outline is sampled on the straight, upper edge, fill away from text.
        assertZoneOutline(bitmap,.132f,.21f);
        assertZoneOutline(bitmap,.132f,.50f);
        assertZoneOutline(bitmap,.868f,.50f);
        captureCalibration(bitmap,".zone-selected.png");
        drawing.colors(0xffdde2ea,0xffe7eaf0,0xff1d2025,0xff315da8,0xfffdfbff);
        drawing.zoneAppearance(0xffe9edf4,0xff747c89,0xffbac2cf,0xffd4e3ff,0xff102d5a);
        drawing.draw(new android.graphics.Canvas(bitmap));
        assertZoneOutline(bitmap,.132f,.21f);
        assertZoneOutline(bitmap,.132f,.50f);
        assertZoneOutline(bitmap,.868f,.50f);
        captureCalibration(bitmap,".zone-light.png");
        bitmap.recycle();
    }

    private static void assertZoneOutline(android.graphics.Bitmap bitmap,float x,float y){
        int edge=bitmap.getPixel(Math.round(20+x*960),Math.round(8+y*384-36*.96f));
        int fill=bitmap.getPixel(Math.round(20+x*960+55*.96f),Math.round(8+y*384));
        int edgeLuma=(android.graphics.Color.red(edge)+android.graphics.Color.green(edge)+android.graphics.Color.blue(edge))/3;
        int fillLuma=(android.graphics.Color.red(fill)+android.graphics.Color.green(fill)+android.graphics.Color.blue(fill))/3;
        org.junit.Assert.assertTrue("Visible outline contrast at "+x+","+y,Math.abs(edgeLuma-fillLuma)>=18);
    }

    private static void tapCalibration(KishiControllerDrawing drawing,float x,float y) {
        float px=20+x*960,py=8+y*384;
        android.view.MotionEvent down=android.view.MotionEvent.obtain(0,0,android.view.MotionEvent.ACTION_DOWN,px,py,0);
        android.view.MotionEvent up=android.view.MotionEvent.obtain(0,10,android.view.MotionEvent.ACTION_UP,px,py,0);
        try{assertEquals(true,drawing.onTouchEvent(down));assertEquals(true,drawing.onTouchEvent(up));}
        finally{down.recycle();up.recycle();}
    }
    private static void captureCalibration(android.graphics.Bitmap bitmap,String suffix) throws Exception {
        String path=System.getenv("HB_CALIBRATION_CAPTURE");
        if(path!=null&&!path.isEmpty())try(java.io.OutputStream out=new java.io.FileOutputStream(path+suffix)){
            assertEquals(true,bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG,100,out));
        }
    }

    @Test public void dashboardBackReturnsHomeAndConnectionDismissalStaysClosed() {
        Activity activity = Robolectric.buildActivity(Activity.class).setup().get();
        CompanionScreen screen = new CompanionScreen(activity);
        screen.selectDashboardPage(1);
        assertTrue(screen.hapticsVisible());
        screen.choosePc(java.util.Collections.emptyList(), java.util.Collections.emptyList(), true, null);
        assertTrue(screen.isChoosingPc());
        assertTrue(screen.back()); // close only the connection modal
        assertFalse(screen.isChoosingPc());
        assertTrue(screen.hapticsVisible());
        assertTrue(screen.back()); // second Back returns to Play
        assertFalse(screen.hapticsVisible());
        assertFalse(screen.back()); // cannot consume Back forever on Home
        screen.selectDashboardPage(1);
        screen.showPlayPage();
        assertFalse(screen.hapticsVisible());
    }

    @Test public void migrationRemovesOnlyTheObsoleteComparisonSetting() {
        Activity activity = Robolectric.buildActivity(Activity.class).setup().get();
        SharedPreferences prefs = activity.getSharedPreferences("appearance_and_features", Context.MODE_PRIVATE);
        prefs.edit().putBoolean("matchLocalIntensity", true).putInt("strength", 67)
                .putInt("left", 32).putInt("right", 84).putInt("nativeSensitivity", 45)
                .putInt("appearance", 2).putInt("preset0", 73).putString("preset0Name", "Example")
                .putBoolean("gyro", true).putBoolean("reconnect", false).commit();
        Map<String, ?> expected = new HashMap<String, Object>(prefs.getAll());
        expected.remove("matchLocalIntensity");
        new CompanionScreen(activity);
        assertFalse(prefs.contains("matchLocalIntensity"));
        assertEquals(expected, prefs.getAll());
        new CompanionScreen(activity);
        assertEquals(expected, prefs.getAll());
    }
}
