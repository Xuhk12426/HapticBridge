"""Adapt the pinned Artemis gameplay activity to HapticBridge-owned controller input."""


def integrate_game(output, replace):
    source = output / "app/src/main"
    java = source / "java/com/limelight"
    game = java / "Game.java"
    # Listing apps and viewing an existing stream do not grant launch authority.
    details = java / "nvstream/http/ComputerDetails.java"
    replace(details, "(permission & (0x04000000 | 0x02000000 | 0x01000000))", "(permission & 0x04000000)")
    replace(details, "(permission & (0x02000000 | 0x01000000))", "(permission & (0x02000000 | 0x04000000))")
    replace(game, "    private ControllerHandler controllerHandler;",
            "    private dev.hapticbridge.mobile.ArtemisSession hapticBridge;")
    replace(game, "        super.onCreate(savedInstanceState);", """        super.onCreate(savedInstanceState);
        hapticBridge = dev.hapticbridge.mobile.ArtemisSession.attach(this);
        if (hapticBridge == null) {
            finish();
            return;
        }""")
    replace(game, "        prefConfig = PreferenceConfiguration.readPreferences(this);",
            """        prefConfig = PreferenceConfiguration.readPreferences(this);
        prefConfig.enablePip = false;""")
    text = game.read_text(encoding="utf-8")
    before = text.index("        int gamepadMask = ControllerHandler.getAttachedControllerMask(this);")
    after = text.index("        // Set to the optimal mode for streaming", before)
    game.write_text(text[:before] + text[after:], encoding="utf-8")
    replace(game, ".setAttachedGamepadMask(gamepadMask)", ".setAttachedGamepadMask(0)")
    replace(game, ".setPersistGamepadsAfterDisconnect(!prefConfig.multiController)",
            ".setPersistGamepadsAfterDisconnect(false)")
    replace(game, "        controllerHandler = new ControllerHandler(this, conn, this, prefConfig);", "")
    text = game.read_text(encoding="utf-8")
    before = text.index("        if (prefConfig.onscreenController) {")
    after = text.index("        //特殊按键屏幕布局", before)
    game.write_text(text[:before] + text[after:], encoding="utf-8")
    text = game.read_text(encoding="utf-8")
    before = text.index("    public void toggleVirtualController(){")
    after = text.index("    private void setPreferredOrientationForActivity()", before)
    game.write_text(text[:before] + text[after:], encoding="utf-8")
    replace(java / "GameMenu.java", """        if (!game.isOnExternalDisplay()) {
            options.add(new MenuOption(getString(R.string.game_menu_toggle_virtual_model), true, game::toggleVirtualController));
        }
""", "")
    replace(java / "GameMenu.java", "        options.add(new MenuOption(getString(R.string.game_menu_quit_session), game::quit));",
            """        options.add(new MenuOption(getString(R.string.game_menu_quit_session), game::quit));
        options.add(new MenuOption(getString(R.string.hb_haptics), game::openHapticBridgeHaptics));
        options.add(new MenuOption(getString(R.string.hb_latency) + " · " + game.hapticBridgeLatencyMode(),
                game::openHapticBridgeLatency));
        options.add(new MenuOption(getString(R.string.hb_dashboard),
                () -> dev.hapticbridge.mobile.ArtemisSession.dashboard(game)));""")
    replace(game, "    private void setPreferredOrientationForActivity()", """    void openHapticBridgeHaptics() { hapticBridge.openHaptics(); }
    void openHapticBridgeLatency() { hapticBridge.openLatency(); }
    String hapticBridgeLatencyMode() { return hapticBridge.latencyModeLabel(); }

    private void setPreferredOrientationForActivity()""")
    decoder = java / "binding/video/MediaCodecDecoderRenderer.java"
    replace(decoder, "    private Activity activity;", """    private Activity activity;
    private final java.util.concurrent.atomic.AtomicBoolean firstFrame = new java.util.concurrent.atomic.AtomicBoolean();
    private void frameSubmitted() {
        if (firstFrame.compareAndSet(false, true) && activity instanceof com.limelight.Game) {
            activity.runOnUiThread(() -> ((com.limelight.Game) activity).hapticVideoFrame());
        }
    }""")
    decoder_text = decoder.read_text(encoding="utf-8")
    # Signal readiness only after a decoder buffer was successfully submitted for display.
    # The pacing helper can retry a failed release, so instrument the successful calls.
    for release in ("videoDecoder.releaseOutputBuffer(bufferIndex, true);",
                    "videoDecoder.releaseOutputBuffer(bufferIndex, frameTimeNanos);",
                    "videoDecoder.releaseOutputBuffer(nextOutputBuffer, frameTimeNanos);",
                    "videoDecoder.releaseOutputBuffer(lastIndex, nowNs);"):
        if release not in decoder_text:
            raise RuntimeError("Missing Artemis video submission path: " + release)
        decoder_text = decoder_text.replace(release, release + " frameSubmitted();")
    decoder.write_text(decoder_text, encoding="utf-8")
    replace(game, "    @Override\n    public void connectionStarted() {", """    public void hapticVideoFrame() {
        if (hapticBridge != null && hapticBridge.ready()) hapticBridge.connected();
    }

    @Override
    public void connectionStarted() {""")
    replace(decoder, """                                long receiveTimeMs, long enqueueTimeMs) {
        if (stopping) {""", """                                long receiveTimeMs, long enqueueTimeMs) {
        try {
            return submitActiveDecodeUnit(decodeUnitData, decodeUnitLength, decodeUnitType, frameNumber,
                    frameType, frameHostProcessingLatency, receiveTimeMs, enqueueTimeMs);
        } catch (IllegalStateException codecDisposed) {
            // MediaCodec can invalidate an already dequeued ByteBuffer during teardown.
            if (stopping) return MoonBridge.DR_OK;
            throw codecDisposed;
        }
    }

    private int submitActiveDecodeUnit(byte[] decodeUnitData, int decodeUnitLength, int decodeUnitType,
                                       int frameNumber, int frameType, char frameHostProcessingLatency,
                                       long receiveTimeMs, long enqueueTimeMs) {
        if (stopping) {""")
    replace(game, "        performanceOverlayView = findViewById(R.id.performanceOverlay);",
            "        performanceOverlayView = findViewById(R.id.performanceOverlay);\n"
            "        hapticBridge.installOverlay((FrameLayout) rootView, performanceOverlayView);")
    replace(java / "preferences/StreamSettings.java", "            // Check custom resolution",
            """            for (String key : new String[]{"category_gamepad_settings", "category_onscreen_controls",
                    "checkbox_enable_pip"}) {
                Preference preference = findPreference(key);
                if (preference != null) {
                    preference.setEnabled(false);
                    preference.setSummary(R.string.hb_input_managed);
                }
            }

            // Check custom resolution""")
    replace(game, """    private void initVirtualController(){
        virtualController = new VirtualController(controllerHandler, (FrameLayout)rootView, this);
        virtualController.refreshLayout();
        virtualController.show();
    }

""", "")
    replace(game, "                conn.start(new AndroidAudioRenderer",
            "                connecting = true;\n                conn.start(new AndroidAudioRenderer")
    replace(game, "            binder.setListener(controllerHandler);", "")
    replace(game, """        if (prefConfig.usbDriver) {
            // Start the USB driver
            bindService(new Intent(this, UsbDriverService.class),
                    usbDriverServiceConnection, Service.BIND_AUTO_CREATE);
        }

""", "")
    replace(game, "                controllerHandler.disableSensors();", "")
    replace(game, "                controllerHandler.enableSensors();", "")
    replace(game, """        if (controllerHandler != null) {
            controllerHandler.destroy();
        }
""", "")
    replace(game, """            if (controllerHandler != null) {
                controllerHandler.stop();
            }
""", "")
    replace(game, "            handled = controllerHandler.handleButtonDown(event);", "            handled = true;")
    replace(game, "            handled = controllerHandler.handleButtonUp(event);", "            handled = true;")
    replace(game, """        int deviceSources = event.getDevice() != null ? event.getDevice().getSources() : 0;
        if ((eventSource & InputDevice.SOURCE_CLASS_JOYSTICK) != 0) {
            if (controllerHandler.handleMotionEvent(event)) {
                return true;
            }
        }
        else if ((deviceSources & InputDevice.SOURCE_CLASS_JOYSTICK) != 0 && controllerHandler.tryHandleTouchpadEvent(event)) {
            return true;
        }
        else if ((eventSource & InputDevice.SOURCE_CLASS_POINTER) != 0 ||""",
            """        if ((event.getDevice() != null && event.getDevice().supportsSource(InputDevice.SOURCE_GAMEPAD)) ||
                (eventSource & InputDevice.SOURCE_CLASS_JOYSTICK) != 0) return true;
        if ((eventSource & InputDevice.SOURCE_CLASS_POINTER) != 0 ||""")
    replace(game, """    @Override
    public void onWindowFocusChanged(boolean hasFocus) {""", """    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        return (hapticBridge != null && hapticBridge.key(event)) || super.dispatchKeyEvent(event);
    }

    @Override
    public boolean dispatchGenericMotionEvent(MotionEvent event) {
        return (hapticBridge != null && hapticBridge.motion(event)) || super.dispatchGenericMotionEvent(event);
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {""")
    replace(game, "        super.onWindowFocusChanged(hasFocus);",
            """        super.onWindowFocusChanged(hasFocus);
        if (hapticBridge == null) return;
        hapticBridge.focus(hasFocus);
        if (inputCaptureProvider == null) return;""")
    replace(game, "        super.onConfigurationChanged(newConfig);",
            """        super.onConfigurationChanged(newConfig);
        if (hapticBridge != null) hapticBridge.focus(hasWindowFocus());""")
    replace(game, "        streamContainer.setOnSurfaceAvailable(() -> {",
            """        streamContainer.setOnSurfaceAvailable(() -> {
            if (!hapticBridge.ready()) {
                finish();
                return;
            }""")
    replace(game, "PlatformBinding.getCryptoProvider(this), serverCert);",
            "PlatformBinding.getCryptoProvider(this), serverCert, hapticBridge::ready);")
    replace(game, "        super.onDestroy();",
            """        super.onDestroy();
        if (hapticBridge == null) return;
        hapticBridge.end();""")
    replace(game, "    protected void onPause() {",
            """    protected void onPause() {
        if (hapticBridge != null) {
            hapticBridge.focus(false);
            if (isFinishing() && conn != null) stopConnection();
        }""")
    replace(game, "            setInputGrabState(false);\n        }\n\n        super.onPause();",
            "            if (inputCaptureProvider != null) setInputGrabState(false);\n        }\n\n        super.onPause();")
    replace(game, "        super.onStop();", """        super.onStop();
        if (hapticBridge == null) return;
        hapticBridge.end();
        finish();""")
    replace(game, "            controllerHandler.stop();\n\n            // Update GameManager",
            "            hapticBridge.end();\n\n            // Update GameManager")
    replace(game, """                    conn.stop();
                    if (httpConn != null && quitOnStop) {
                        try {
                            sleep(1000);
                            httpConn.quitApp();
                            Game.this.runOnUiThread(() -> Toast.makeText(Game.this, getResources().getString(R.string.applist_quit_success) + " " + appName, Toast.LENGTH_LONG).show());
                        } catch (Exception e) {
                            Game.this.runOnUiThread(() -> Toast.makeText(Game.this, e.getMessage(), Toast.LENGTH_LONG).show());
                        }
                    }""".replace("Game.this, getResources()", "Game.this, Game.this.getResources()"),
            """                    conn.stop(httpConn != null && quitOnStop ? () -> {
                        try {
                            sleep(1000);
                            httpConn.quitApp();
                            Game.this.runOnUiThread(() -> Toast.makeText(Game.this, Game.this.getResources().getString(R.string.applist_quit_success) + " " + appName, Toast.LENGTH_LONG).show());
                        } catch (Exception e) {
                            Game.this.runOnUiThread(() -> Toast.makeText(Game.this, e.getMessage(), Toast.LENGTH_LONG).show());
                        }
                    } : null);""")
    replace(game, "                controllerHandler.stop();\n                timerHandler",
            "                hapticBridge.end();\n                timerHandler")
    replace(game, "        if (prefConfig.enableRumble) {\n            LimeLog.info(String.format((Locale)null, "
            '"Rumble on gamepad %d: %04x %04x", controllerNumber, lowFreqMotor, highFreqMotor));\n'
            "            controllerHandler.handleRumble(controllerNumber, lowFreqMotor, highFreqMotor);\n        }", "")
    replace(game, '        LimeLog.info(String.format((Locale)null, '
            '"Rumble on gamepad triggers %d: %04x %04x", controllerNumber, leftTrigger, rightTrigger));\n\n'
            "        controllerHandler.handleRumbleTriggers(controllerNumber, leftTrigger, rightTrigger);", "")
    replace(game, "        controllerHandler.handleSetMotionEventState(controllerNumber, motionType, reportRateHz);", "")
    replace(game, "        controllerHandler.handleSetControllerLED(controllerNumber, r, g, b);", "")
    replace(game, "    public void connectionTerminated(final int errorCode) {",
            """    public void connectionTerminated(final int errorCode) {
        if (hapticBridge != null && !hapticBridge.ready()) {
            runOnUiThread(() -> {
                if (!hapticBridge.recover()) { hapticBridge.end(); finish(); }
            });
            return;
        }
        runOnUiThread(hapticBridge::end);""")
    replace(game, """                connected = true;
                connecting = false;""", """                if (!hapticBridge.ready()) {
                    finish();
                    return;
                }
                connected = true;
                connecting = false;""")
    replace(game, """                    Dialog.displayDialog(Game.this, getResources().getString(R.string.conn_error_title), dialogText, true);""",
            """                    hapticBridge.launchFailed(errorCode);
                    if (errorCode == 403) {
                        dialogText += "\\n\\nApollo recognized this phone but refused the launch. Ask the PC owner to enable Launch Apps for this phone in Apollo, then retry. You do not need a new PIN.";
                    }
                    hapticBridge.end();
                    Dialog.displayDialog(Game.this, getResources().getString(R.string.conn_error_title), dialogText, true);""")
    replace(game, """        if(prefConfig.enableBackMenu){
            showGameMenu(null);
            return;
        }
        super.onBackPressed();""", "        finish();")
    if "controllerHandler" in game.read_text(encoding="utf-8"):
        raise RuntimeError("Unexpected Artemis controller handler entry point")

    connection = java / "nvstream/NvConnection.java"
    integrate_connection(connection, replace)
    integrate_native_start(source, java, replace)
    # The optional native command asks the host for legacy controller rumble.
    native_input = source / "jni/moonlight-core/moonlight-common-c/src/InputStream.c"
    text = native_input.read_text(encoding="utf-8")
    start = text.index("// This function tells GFE that we support haptics")
    end = text.index("\n}\n", start) + len("\n}\n")
    native_input.write_text(text[:start] + text[end:], encoding="utf-8")
    replace(native_input, """    // GFE will not send haptics events without this magic packet first
    sendEnableHaptics();
""", "")


def integrate_native_start(source, java, replace):
    # Reset interruption before Java exposes the startup to cancellation. A
    # reset inside LiStartConnection could overwrite an already requested stop.
    moonlight = source / "jni/moonlight-core"
    native = moonlight / "moonlight-common-c/src"
    replace(native / "Connection.c",
            "    ConnectionInterrupted = false;\n", "")
    replace(native / "Connection.c", "void LiInterruptConnection(void) {",
            """void LiPrepareConnectionStart(void) {
    ConnectionInterrupted = false;
}

void LiInterruptConnection(void) {""")
    replace(native / "Limelight.h", "void LiInterruptConnection(void);",
            "void LiInterruptConnection(void);\nvoid LiPrepareConnectionStart(void);")
    replace(moonlight / "simplejni.c", """JNIEXPORT void JNICALL
Java_com_limelight_nvstream_jni_MoonBridge_interruptConnection""",
            """JNIEXPORT void JNICALL
Java_com_limelight_nvstream_jni_MoonBridge_prepareConnectionStart(JNIEnv *env, jclass clazz) {
    LiPrepareConnectionStart();
}

JNIEXPORT void JNICALL
Java_com_limelight_nvstream_jni_MoonBridge_interruptConnection""")
    replace(java / "nvstream/jni/MoonBridge.java", "    public static native void interruptConnection();",
            "    public static native void prepareConnectionStart();\n"
            "    public static native void interruptConnection();")


def integrate_connection(connection, replace):
    replace(connection, "    private final Context appContext;", """    private final Context appContext;
    private final java.util.function.BooleanSupplier controllerOwned;
    private final Object nativeState = new Object();
    private volatile boolean stopping;
    private boolean nativeStarting;
    private boolean nativeOwned;""")
    replace(connection, "X509Certificate serverCert)\n    {",
            "X509Certificate serverCert, java.util.function.BooleanSupplier controllerOwned)\n    {")
    replace(connection, "        this.appContext = appContext;",
            "        this.appContext = appContext;\n        this.controllerOwned = controllerOwned;")
    replace(connection, """    public void stop() {
        // Interrupt any pending connection. This is thread-safe.
        MoonBridge.interruptConnection();

        // Moonlight-core is not thread-safe with respect to connection start and stop, so
        // we must not invoke that functionality in parallel.
        synchronized (MoonBridge.class) {
            MoonBridge.stopConnection();
            MoonBridge.cleanupBridge();
        }

        // Now a pending connection can be processed
        connectionAllowed.release();""", """    public void stop(Runnable afterStop) {
        synchronized (nativeState) {
            if (stopping) return;
            stopping = true;
            if (nativeStarting) MoonBridge.interruptConnection();
        }
        boolean release = false;
        try {
            synchronized (MoonBridge.class) {
                if (!nativeOwned) return;
                nativeOwned = false;
                release = true;
                try {
                    MoonBridge.stopConnection();
                } finally {
                    MoonBridge.cleanupBridge();
                }
            }
            if (afterStop != null) afterStop.run();
        } finally {
            if (release) connectionAllowed.release();
        }""")
    replace(connection, "    private InetAddress resolveServerAddress()",
            "    private boolean canStart() { return !stopping && controllerOwned.getAsBoolean(); }\n\n"
            "    private InetAddress resolveServerAddress()")
    for indent, request in (
            (20, 'if (!h.launchApp(context, "resume"'),
            (12, 'if (!h.quitApp())'),
            (8, 'if (!h.launchApp(context, "launch"'),
    ):
        anchor = " " * indent + request
        replace(connection, anchor, " " * indent + "if (!canStart()) return false;\n" + anchor)
    replace(connection, "                    boolean retry = false;",
            "                    if (!canStart()) return;\n                    boolean retry = false;")
    replace(connection, "                        if (!startApp()) {",
            "                        if (!startApp()) {\n                            if (!canStart()) return;")
    text = connection.read_text(encoding="utf-8")
    start = text.index("    public void start(final AudioRenderer")
    worker = text.index("                context.connListener", start)
    acquire = text.index("                // Acquire the connection semaphore", worker)
    bridge = text.index("                synchronized (MoonBridge.class)", acquire)
    native_call = text.index("                    int ret = MoonBridge.startConnection", bridge)
    result = text.index("                    if (ret != 0)", native_call)
    end = text.index("    public void sendExecServerCmd", result)
    startup = text[worker:acquire]
    startup = "\n".join(line[8:] if line.startswith("        ") else line for line in startup.splitlines())
    startup = startup.replace("return;", "return false;")
    start_native = text[native_call:result]
    start_native = "\n".join(line[8:] for line in start_native.splitlines())
    connection.write_text(text[:start] + """    public void start(AudioRenderer audioRenderer, VideoDecoderRenderer videoDecoderRenderer,
            NvConnectionListener connectionListener) {
        new Thread(() -> {
            try {
                if (!connectionAllowed.tryAcquire(10, java.util.concurrent.TimeUnit.SECONDS)) {
                    if (canStart()) connectionListener.stageFailed("Previous stream cleanup", 0, -1);
                    return;
                }
            } catch (InterruptedException error) {
                Thread.currentThread().interrupt();
                return;
            }
            boolean started = false;
            try {
                started = startWithPermit(audioRenderer, videoDecoderRenderer, connectionListener);
            } finally {
                if (!started) connectionAllowed.release();
            }
        }, "artemis-stream-start").start();
    }

    private boolean startWithPermit(AudioRenderer audioRenderer, VideoDecoderRenderer videoDecoderRenderer,
            NvConnectionListener connectionListener) {
        if (!canStart()) return false;
""" + startup + """
        synchronized (MoonBridge.class) {
            synchronized (nativeState) {
                if (!canStart()) return false;
                MoonBridge.prepareConnectionStart();
                nativeStarting = true;
            }
            try {
                MoonBridge.setupBridge(videoDecoderRenderer, audioRenderer, connectionListener);
""" + "\n".join("    " + line for line in start_native.splitlines()) + """
                nativeOwned = ret == 0;
                return nativeOwned;
            } finally {
                synchronized (nativeState) { nativeStarting = false; }
                if (!nativeOwned) MoonBridge.cleanupBridge();
            }
        }
    }

""" + text[end:], encoding="utf-8")
