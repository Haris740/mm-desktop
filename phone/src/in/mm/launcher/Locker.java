package in.mm.launcher;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.KeyguardManager;
import android.content.DialogInterface;
import android.content.Intent;
import android.hardware.fingerprint.FingerprintManager;
import android.os.CancellationSignal;

/* Asks for a fingerprint, or the phone's PIN, before something private is shown. */
class Locker {
    static final int PIN = 90;

    private final Activity home;
    private Runnable then;
    private CancellationSignal listening;
    private AlertDialog box;

    Locker(Activity home) { this.home = home; }

    boolean possible() { return ((KeyguardManager) home.getSystemService(Activity.KEYGUARD_SERVICE)).isKeyguardSecure(); }

    @SuppressWarnings("deprecation")
    void ask(Runnable after) {
        stop();
        then = after;
        FingerprintManager finger = null;
        try {
            finger = (FingerprintManager) home.getSystemService(Activity.FINGERPRINT_SERVICE);
            if (finger != null && !(finger.isHardwareDetected() && finger.hasEnrolledFingerprints())) finger = null;
        } catch (SecurityException e) { finger = null; }
        if (finger == null) { pin(); return; }
        box = new AlertDialog.Builder(home).setTitle("Private apps").setMessage("Touch the fingerprint sensor.")
                .setPositiveButton("Use PIN", new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int w) { cancel(); pin(); }
                }).setNegativeButton("Cancel", null)
                .setOnDismissListener(new DialogInterface.OnDismissListener() {
                    @Override public void onDismiss(DialogInterface d) { cancel(); }
                }).show();
        listening = new CancellationSignal();
        finger.authenticate(null, listening, 0, new FingerprintManager.AuthenticationCallback() {
            @Override public void onAuthenticationSucceeded(FingerprintManager.AuthenticationResult r) {
                if (box != null) box.dismiss();
                done();
            }
            @Override public void onAuthenticationFailed() { if (box != null) box.setMessage("Not recognised. Try again."); }
            @Override public void onAuthenticationError(int code, CharSequence why) {
                /* 5 is our own cancelling */
                if (code != 5 && box != null) box.setMessage(why);
            }
        }, null);
    }

    private void pin() {
        Intent i = ((KeyguardManager) home.getSystemService(Activity.KEYGUARD_SERVICE))
                .createConfirmDeviceCredentialIntent("Private apps", "Confirm it's you");
        if (i != null) home.startActivityForResult(i, PIN);
    }

    void result(int result) { if (result == Activity.RESULT_OK) done(); else then = null; }

    private void done() {
        Runnable r = then;
        then = null;
        if (r != null) r.run();
    }

    private void cancel() {
        if (listening != null) listening.cancel();
        listening = null;
    }

    void stop() {
        cancel();
        if (box != null) box.dismiss();
        box = null;
    }
}
