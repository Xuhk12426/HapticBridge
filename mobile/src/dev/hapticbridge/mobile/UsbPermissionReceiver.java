package dev.hapticbridge.mobile;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Receives the explicit USB permission PendingIntent, scoped to this package. */
public final class UsbPermissionReceiver extends BroadcastReceiver {
    static UsbController owner;

    @Override public void onReceive(Context context, Intent intent) {
        if (owner != null) owner.permissionResult(intent);
    }
}
