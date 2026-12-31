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

    @Test public void singlePhysicalKishiWithSeparateLogicalButtonsAndAxes() throws Exception {
        ControllerReports reports = new ControllerReports();
        KishiInput input = new KishiInput(reports);
        KishiInput.Node buttons = new KishiInput.Node(17,0x1532,0x0717,true,false,0,false,false);
        KishiInput.Node sticks = new KishiInput.Node(18,0x1532,0x0717,true,true,4,true,true);
        KishiInput.Node foreign = new KishiInput.Node(19,0x1234,0x0717,true,true,4,true,true);
        java.util.List<KishiInput.Node> nodes = java.util.Arrays.asList(buttons,sticks,foreign);
        input.updateTopology(true,nodes,-1,-1);
        assertFalse(reports.physicalState().attached); // no proof of one physical controller
        input.updateTopology(true,java.util.Collections.singletonList(sticks),-1,-1,true);
        assertFalse(reports.physicalState().attached); // two physical attachments, only one enumerated node
        input.updateTopology(true,nodes,0x1532,0x0717);
        assertEquals(true,reports.physicalState().attached);
        assertEquals(true,input.key(new android.view.KeyEvent(0,1,0,96,0,0,17,0)));
        assertEquals(0x20,reports.physicalState().buttons);
        assertFalse(input.key(new android.view.KeyEvent(0,1,0,97,0,0,19,0)));
        assertEquals(0x20,reports.physicalState().buttons);
        android.view.MotionEvent.PointerCoords coords=new android.view.MotionEvent.PointerCoords();
        coords.setAxisValue(android.view.MotionEvent.AXIS_X,.5f);
        android.view.MotionEvent.PointerProperties props=new android.view.MotionEvent.PointerProperties(); props.id=0;
        android.view.MotionEvent move=android.view.MotionEvent.obtain(0,1,2,1,
                new android.view.MotionEvent.PointerProperties[]{props},new android.view.MotionEvent.PointerCoords[]{coords},
                0,0,1,1,18,0,android.view.InputDevice.SOURCE_JOYSTICK,0);
        assertEquals(true,input.motion(move)); move.recycle();
        assertEquals(192,reports.physicalState().lx);
        // A second logical node must not reset analog position from an empty joystick event.
        coords.setAxisValue(android.view.MotionEvent.AXIS_X,0);
        move=android.view.MotionEvent.obtain(0,2,2,1,new android.view.MotionEvent.PointerProperties[]{props},
                new android.view.MotionEvent.PointerCoords[]{coords},0,0,1,1,17,0,android.view.InputDevice.SOURCE_JOYSTICK,0);
        assertFalse(input.motion(move)); move.recycle(); assertEquals(192,reports.physicalState().lx);
        // Actual HB05/HB36 42-byte controller payload, not merely local drawing state.
        byte[] packet=firstInputFrame(reports);
        assertEquals(42,packet.length); assertEquals(1,packet[8]); assertEquals(0x20,packet[11]&255);
        assertEquals(192,packet[12]&255); assertEquals(1,packet[19]);
        input.key(new android.view.KeyEvent(0,2,0,96,0,0,18,0));
        input.key(new android.view.KeyEvent(0,3,1,96,0,0,17,0));
        assertEquals(0x20,reports.physicalState().buttons); // duplicate logical press still held
        input.key(new android.view.KeyEvent(0,3,1,96,0,0,18,0));
        assertEquals(0,reports.physicalState().buttons);
        input.updateTopology(false,nodes,0x1532,0x0717);
        assertFalse(reports.physicalState().attached);
        assertEquals(0,firstInputFrame(reports)[8]);
    }

    private static byte[] firstInputFrame(ControllerReports reports) throws Exception {
        final byte[][] captured={null}; final java.io.IOException done=new java.io.IOException("captured");
        try { reports.write(new java.io.OutputStream() {
            public void write(int b) { throw new AssertionError("Expected full frame"); }
            public void write(byte[] data,int offset,int len) throws java.io.IOException {
                captured[0]=java.util.Arrays.copyOfRange(data,offset,offset+len);throw done;
            }
        },true); } catch(java.io.IOException e) { if(e!=done)throw e; }
        return captured[0];
    }

    @Test public void manualStopRejectsLateReadyAndNeutralizesReportUntilNewTransport() throws Exception {
        ControllerReports reports=new ControllerReports();
        reports.startTransport(); reports.update(new ControllerReports.State(true,0x20,8,220,128,128,128,0,0));
        reports.controllerStatus(true); reports.setPanel(true); reports.panelButton(1,true,true);
        assertEquals(1,firstInputFrame(reports)[8]);
        CompanionNavigation nav=new CompanionNavigation(); nav.restoreController();
        assertEquals(CompanionNavigation.Screen.CONTROLLER,nav.target(true,true));
        nav.showDashboard(); reports.stopTransport();
        reports.controllerStatus(true); // late authenticated Windows readiness frame
        reports.setPanel(true); reports.panelButton(2,true,true);
        reports.update(new ControllerReports.State(true,0x40,8,255,128,128,128,10,20));
        assertFalse(reports.companionReady); assertEquals(true,reports.physicalState().attached);
        byte[] neutral=firstInputFrame(reports);
        assertEquals(0,neutral[8]);assertEquals(0,neutral[11]);assertEquals(128,neutral[12]&255);assertEquals(0,neutral[19]);
        assertEquals(CompanionNavigation.Screen.DASHBOARD,nav.target(true,true));
        reports.startTransport(); reports.controllerStatus(true);
        assertEquals(true,reports.companionReady);byte[] restored=firstInputFrame(reports);assertEquals(1,restored[8]);assertEquals(0,restored[18]);
    }

    @Test public void deliberateUsbDisconnectSurvivesRepeatedReadinessAndResetsOnAttachmentChange() {
        ControllerReadiness.ManualUsbDisconnect<String> hold=new ControllerReadiness.ManualUsbDisconnect<>();
        assertEquals(true,hold.allowsAutomatic("usb-A"));hold.disconnect("usb-A");
        for(int i=0;i<50;i++)assertFalse(hold.allowsAutomatic("usb-A"));
        hold.reconnect();assertEquals(true,hold.allowsAutomatic("usb-A"));
        hold.disconnect("usb-A");assertEquals(true,hold.allowsAutomatic(null));
        assertEquals(true,hold.allowsAutomatic("usb-A"));
        hold.disconnect("usb-A");assertEquals(true,hold.allowsAutomatic("usb-B"));
    }
    @Test public void independentSignedPeaksResetAfterEachSample() {
        dev.kishilab.diagnostics.PcmPlayback.takePeaks();
        dev.kishilab.diagnostics.PcmPlayback.recordSignal(new short[]{-32768, 0, 123, -456}, 0, 4);
        dev.kishilab.diagnostics.PcmPlayback.recordSignal(new short[]{1, 1024}, 0, 2);
        assertEquals((32768L << 32) | 1024L, dev.kishilab.diagnostics.PcmPlayback.takePeaks());
        assertEquals(0L, dev.kishilab.diagnostics.PcmPlayback.takePeaks());
    }

    @Test public void previewTargetsOnlyEnableCurrentChoiceWhenModificationUnavailable() {
        for (int i = 0; i < dev.kishilab.diagnostics.SensaPreviewTarget.values().length; i++) {
            assertEquals(i == 0, RenderingMode.previewChoiceEnabled(i, 0, false));
            assertEquals(i == 3, RenderingMode.previewChoiceEnabled(i, 3, false));
            assertEquals(true, RenderingMode.previewChoiceEnabled(i, 0, true));
        }
        assertFalse(RenderingMode.previewChoiceEnabled(-1, 0, true));
        assertFalse(RenderingMode.previewChoiceEnabled(99, 0, true));
    }
    @Test public void localProfileLabelDistinguishesReadyPlayingAndUnknownProvider() {
        assertEquals("Ready Profile E", RenderingMode.localProfileLabel(false, "HyperSense Native"));
        assertEquals("Active Profile G", RenderingMode.localProfileLabel(true, "Profile G · Custom Sensa HD provider"));
        assertEquals("Active Profile F", RenderingMode.localProfileLabel(true, dev.kishilab.diagnostics.SensaHdProtocol.PROFILE));
        assertEquals("", RenderingMode.localProfileLabel(true, "unknown"));
    }
    @Test public void wirelessProfileLabelUsesActiveProviderNotSelectedIntent() {
        assertEquals("Active Profile E", RenderingMode.wirelessProfileLabel(true,
                "HyperSense Native · requested MEDIUM sensitivity", RenderingMode.UNIVERSAL));
        assertEquals("Active Profile F", RenderingMode.wirelessProfileLabel(true,
                dev.kishilab.diagnostics.SensaHdProtocol.PROFILE, RenderingMode.V2));
        assertEquals("Active Profile G", RenderingMode.wirelessProfileLabel(true,
                "Profile G · V2 Pro PCM preview", RenderingMode.SENSA));
        assertEquals("Selected Profile G (output not active)", RenderingMode.wirelessProfileLabel(false,
                "Profile G · old output", RenderingMode.UNIVERSAL));
        assertEquals("Selected Profile F (output not active)", RenderingMode.wirelessProfileLabel(true,
                "unknown provider", RenderingMode.SENSA));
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
