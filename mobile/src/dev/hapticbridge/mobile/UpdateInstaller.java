package dev.hapticbridge.mobile;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.content.pm.SigningInfo;
import android.os.Build;
import android.net.Uri;
import android.provider.Settings;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.UUID;

/** Hands a downloaded package to the system installer and reports its outcome. */
final class UpdateInstaller {
    static final String STATUS_ACTION = "dev.hapticbridge.mobile.UPDATE_STATUS";
    // The standalone build uses the API 29 stubs. These flags were added in API 31 and 33.
    private static final int MUTABLE = 1 << 25, RECEIVER_NOT_EXPORTED = 4;

    interface Callback {
        void result(String message, boolean success);
    }

    private static volatile StatusReceiver active;

    private UpdateInstaller() { }

    static boolean installAllowed(Context context) {
        return context.getPackageManager().canRequestPackageInstalls();
    }

    static Intent unknownSourcesSettings(Context context) {
        return new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:" + context.getPackageName()));
    }

    /**
     * Streams {@code apk} into a full-install session and commits it with a status broadcast.
     * Call it from a worker thread; the stream is blocking. On Android 10 the broadcast carries
     * the final status directly. On Android 11 and newer the first broadcast is
     * {@code STATUS_PENDING_USER_ACTION}: launch the confirmation intent from {@code EXTRA_INTENT}
     * and keep the receiver registered until the final status arrives. {@link #detach} removes
     * the receiver if the activity dies first.
     */
    static void install(Activity activity, File apk, Callback callback) {
        install(activity, apk, null, callback);
    }

    static void install(Activity activity, File apk, UpdateRelease release, Callback callback) {
        Context context = activity.getApplicationContext();
        PackageInstaller installer = activity.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        PackageInstaller.Session session = null;
        try {
            if (!isExpectedUpdate(context, apk, release) || !UpdatePackageAbi.compatible(apk, Build.SUPPORTED_ABIS)) {
                callback.result("The package has an unexpected identity, version, signer or CPU architecture.", false);
                return;
            }
            params.setAppPackageName(context.getPackageName());
            detach(context);
            int sessionId = installer.createSession(params);
            session = installer.openSession(sessionId);
            String statusAction = STATUS_ACTION + "." + UUID.randomUUID();
            int flags = PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= 31) flags |= MUTABLE;
            PendingIntent pending = PendingIntent.getBroadcast(context, sessionId,
                    new Intent(statusAction).setPackage(context.getPackageName()), flags);
            StatusReceiver receiver = new StatusReceiver(statusAction, callback);
            active = receiver;
            if (Build.VERSION.SDK_INT >= 33)
                context.registerReceiver(receiver, new IntentFilter(statusAction), RECEIVER_NOT_EXPORTED);
            else context.registerReceiver(receiver, new IntentFilter(statusAction));
            InputStream input = new FileInputStream(apk);
            try {
                OutputStream output = session.openWrite("hapticbridge-update.apk", 0, apk.length());
                try {
                    byte[] buffer = new byte[65536];
                    int count;
                    while ((count = input.read(buffer)) >= 0) output.write(buffer, 0, count);
                    session.fsync(output);
                } finally {
                    output.close();
                }
            } finally {
                input.close();
            }
            session.commit(pending.getIntentSender());
        } catch (IOException | RuntimeException failure) {
            if (session != null) try { session.abandon(); } catch (RuntimeException ignored) { }
            detach(context);
            callback.result("The package could not be handed to the installer.", false);
        } finally {
            if (session != null) session.close();
        }
    }

    @SuppressWarnings("deprecation")
    private static boolean isExpectedUpdate(Context context, File apk, UpdateRelease release) {
        try {
            PackageManager manager = context.getPackageManager();
            // Android 10 only collects archive certificates when GET_SIGNATURES is
            // requested. Keep using SigningInfo for all trust and lineage checks.
            int flags = PackageManager.GET_SIGNING_CERTIFICATES;
            if (Build.VERSION.SDK_INT == 29) flags |= PackageManager.GET_SIGNATURES;
            PackageInfo candidate = manager.getPackageArchiveInfo(apk.getAbsolutePath(), flags);
            PackageInfo installed = manager.getPackageInfo(context.getPackageName(), PackageManager.GET_SIGNING_CERTIFICATES);
            if (candidate == null || !context.getPackageName().equals(candidate.packageName)
                    || candidate.getLongVersionCode() <= installed.getLongVersionCode()) return false;
            if (release != null && !release.matchesPackageVersion(candidate.versionName)) return false;
            SigningInfo oldSigners = installed.signingInfo, newSigners = candidate.signingInfo;
            if (oldSigners == null || newSigners == null) return false;
            Signature[] oldCurrent = oldSigners.getApkContentsSigners();
            Signature[] newCurrent = newSigners.getApkContentsSigners();
            if (sameSigners(oldCurrent, newCurrent)) return true;
            // A single-signer rotation must include the installed signer in its verified history.
            return !oldSigners.hasMultipleSigners() && !newSigners.hasMultipleSigners()
                    && oldCurrent != null && oldCurrent.length == 1
                    && contains(newSigners.getSigningCertificateHistory(), oldCurrent[0]);
        } catch (PackageManager.NameNotFoundException | RuntimeException failure) {
            return false;
        }
    }

    private static boolean contains(Signature[] values, Signature value) {
        if (values == null || value == null) return false;
        for (Signature item : values) if (value.equals(item)) return true;
        return false;
    }

    private static boolean sameSigners(Signature[] a, Signature[] b) {
        if (a == null || b == null || a.length == 0 || a.length != b.length) return false;
        for (Signature signer : a) if (!contains(b, signer)) return false;
        return true;
    }

    /** Removes the status receiver when the installing activity is gone before the status arrives. */
    static void detach(Context context) {
        if (active == null) return;
        try {
            context.unregisterReceiver(active);
        } catch (IllegalArgumentException ignored) {
            // Already unregistered by a delivered status.
        }
        active = null;
    }

    static final class StatusReceiver extends BroadcastReceiver {
        private final String action;
        private final Callback callback;

        StatusReceiver(String action, Callback callback) {
            this.action = action;
            this.callback = callback;
        }

        @Override public void onReceive(Context context, Intent intent) {
            if (!action.equals(intent.getAction())) return;
            int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, Integer.MIN_VALUE);
            UpdateInstallStatus.Behavior behavior = UpdateInstallStatus.behavior(status);
            if (behavior == UpdateInstallStatus.Behavior.CONFIRM) {
                Intent confirm = intent.getParcelableExtra(Intent.EXTRA_INTENT);
                if (confirm == null) {
                    unregister(context);
                    callback.result("The system did not provide an installation confirmation.", false);
                    return;
                }
                confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try {
                    context.startActivity(confirm);
                } catch (RuntimeException unavailable) {
                    unregister(context);
                    callback.result("Android could not open the installation confirmation. Retry from HapticBridge.", false);
                }
                return;
            }
            unregister(context);
            String message = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
            if (behavior == UpdateInstallStatus.Behavior.COMPLETE)
                callback.result("Update installed. Close and reopen HapticBridge to run the new version.", true);
            else
                callback.result(describe(status, message), false);
        }

        private void unregister(Context context) {
            try {
                context.unregisterReceiver(this);
            } catch (IllegalArgumentException ignored) {
                // Already unregistered.
            }
            if (active == this) active = null;
        }
    }

    static String describe(int status, String message) {
        String reason;
        if (status == PackageInstaller.STATUS_FAILURE_BLOCKED)
            reason = "The system blocked the update. Check the install restrictions for this app.";
        else if (status == PackageInstaller.STATUS_FAILURE_INVALID)
            reason = "The package is not a valid update for this app. Its signature may not match the installed build.";
        else if (status == PackageInstaller.STATUS_FAILURE_CONFLICT)
            reason = "The package conflicts with the installed app. An integrated Artemis build cannot be replaced by a standalone update.";
        else if (status == PackageInstaller.STATUS_FAILURE_STORAGE)
            reason = "There is not enough storage to install the update.";
        else if (status == PackageInstaller.STATUS_FAILURE_ABORTED)
            reason = "The system cancelled the installation.";
        else if (status == PackageInstaller.STATUS_FAILURE_INCOMPATIBLE)
            reason = "The package is not compatible with this device.";
        else
            reason = "The installation failed.";
        if (message != null && !message.isEmpty() && !message.equals(reason)) reason = reason + " (" + message + ")";
        return reason;
    }
}
