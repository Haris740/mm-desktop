package in.mm.launcher;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.ComponentName;
import android.content.Intent;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioManager;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.os.Handler;
import android.os.SystemClock;
import android.provider.Settings;
import android.text.TextUtils;
import android.view.*;
import android.widget.*;
import java.util.List;

/* The player on the widget screen: cover, song, progress and controls. */
class MusicCard {
    private final Activity home;
    private final int accent;
    private final Handler handler = new Handler();
    private LinearLayout card;
    private ImageView cover;
    private TextView title, artist, play, allow;
    private ProgressBar bar;
    private MediaController player;
    private boolean showing;

    private final Runnable tick = new Runnable() {
        @Override public void run() { update(); }
    };

    MusicCard(Activity home, int accent) {
        this.home = home;
        this.accent = accent;
    }

    private int dp(int v) { return Math.round(v * home.getResources().getDisplayMetrics().density); }

    private boolean allowed() {
        String on = Settings.Secure.getString(home.getContentResolver(), "enabled_notification_listeners");
        return on != null && on.contains(home.getPackageName() + "/");
    }

    private TextView text(int sp, int colour, Typeface face) {
        TextView t = new TextView(home);
        t.setTextSize(sp);
        t.setTextColor(colour);
        t.setTypeface(face);
        t.setSingleLine(true);
        t.setEllipsize(TextUtils.TruncateAt.END);
        return t;
    }

    View view(Typeface medium, Typeface bold) {
        card = new LinearLayout(home);
        card.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable back = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[]{(accent & 0xffffff) | 0x55000000, 0xee1f2435});
        back.setCornerRadius(dp(22));
        back.setStroke(dp(1), 0x33ffffff);
        card.setBackground(back);
        card.setPadding(dp(14), dp(14), dp(14), dp(8));

        LinearLayout top = new LinearLayout(home);
        top.setGravity(Gravity.CENTER_VERTICAL);
        cover = new ImageView(home);
        cover.setScaleType(ImageView.ScaleType.CENTER_CROP);
        GradientDrawable empty = new GradientDrawable();
        empty.setColor(0x33ffffff);
        empty.setCornerRadius(dp(14));
        cover.setBackground(empty);
        cover.setClipToOutline(true);
        top.addView(cover, new LinearLayout.LayoutParams(dp(64), dp(64)));
        LinearLayout words = new LinearLayout(home);
        words.setOrientation(LinearLayout.VERTICAL);
        words.setPadding(dp(14), 0, 0, 0);
        title = text(17, 0xfff3f4ff, bold);
        artist = text(13, 0xffc5cbe0, medium);
        words.addView(title);
        words.addView(artist);
        top.addView(words, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1));
        top.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openPlayer(); }
        });
        card.addView(top);

        bar = new ProgressBar(home, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(1000);
        bar.getProgressDrawable().setColorFilter(accent, PorterDuff.Mode.SRC_IN);
        LinearLayout.LayoutParams b = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(10));
        b.topMargin = dp(10);
        card.addView(bar, b);

        LinearLayout keys = new LinearLayout(home);
        String[] signs = {"\u23EE\uFE0E", "\u23EF\uFE0E", "\u23ED\uFE0E"};
        final int[] codes = {KeyEvent.KEYCODE_MEDIA_PREVIOUS, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, KeyEvent.KEYCODE_MEDIA_NEXT};
        for (int i = 0; i < 3; i++) {
            final int code = codes[i];
            TextView t = text(i == 1 ? 30 : 22, i == 1 ? accent : 0xfff3f4ff, medium);
            t.setText(signs[i]);
            t.setGravity(Gravity.CENTER);
            t.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    AudioManager a = (AudioManager) home.getSystemService(Activity.AUDIO_SERVICE);
                    a.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_DOWN, code));
                    a.dispatchMediaKeyEvent(new KeyEvent(KeyEvent.ACTION_UP, code));
                    handler.removeCallbacks(tick);
                    handler.postDelayed(tick, 400);
                }
            });
            if (i == 1) play = t;
            keys.addView(t, new LinearLayout.LayoutParams(0, dp(48), 1));
        }
        card.addView(keys);

        allow = text(12, accent, medium);
        allow.setText("Show the song and cover");
        allow.setGravity(Gravity.CENTER);
        allow.setPadding(0, dp(4), 0, dp(8));
        allow.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                try { home.startActivity(new Intent("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS")); }
                catch (Exception e) { Toast.makeText(home, "Look for Notification access in Settings", Toast.LENGTH_LONG).show(); }
            }
        });
        card.addView(allow);
        update();
        return card;
    }

    /* Only looked at while the widget screen is the one on show. */
    void show(boolean on) {
        showing = on;
        handler.removeCallbacks(tick);
        if (on) update();
    }

    private void openPlayer() {
        if (player == null) return;
        PendingIntent open = player.getSessionActivity();
        try { if (open != null) open.send(); }
        catch (PendingIntent.CanceledException e) { /* the player has gone */ }
    }

    private MediaController current() {
        if (!allowed()) return null;
        try {
            List<MediaController> all = ((MediaSessionManager) home.getSystemService(Activity.MEDIA_SESSION_SERVICE))
                    .getActiveSessions(new ComponentName(home, MediaAccess.class));
            for (MediaController c : all)
                if (c.getPlaybackState() != null && c.getPlaybackState().getState() == PlaybackState.STATE_PLAYING) return c;
            return all.isEmpty() ? null : all.get(0);
        } catch (SecurityException e) { return null; }
    }

    private void update() {
        handler.removeCallbacks(tick);
        if (card == null) return;
        boolean may = allowed();
        allow.setVisibility(may ? View.GONE : View.VISIBLE);
        player = current();
        boolean playing = ((AudioManager) home.getSystemService(Activity.AUDIO_SERVICE)).isMusicActive();
        MediaMetadata song = player == null ? null : player.getMetadata();
        CharSequence name = song == null ? null : song.getText(MediaMetadata.METADATA_KEY_TITLE);
        CharSequence by = song == null ? null : song.getText(MediaMetadata.METADATA_KEY_ARTIST);
        title.setText(name != null ? name : playing ? "Playing" : "Nothing playing");
        artist.setText(by != null ? by : "Music");
        Bitmap art = song == null ? null : song.getBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART);
        if (art == null && song != null) art = song.getBitmap(MediaMetadata.METADATA_KEY_ART);
        cover.setImageBitmap(art);
        PlaybackState state = player == null ? null : player.getPlaybackState();
        if (state != null) playing = state.getState() == PlaybackState.STATE_PLAYING;
        long long_ = song == null ? 0 : song.getLong(MediaMetadata.METADATA_KEY_DURATION);
        if (state != null && long_ > 0) {
            long at = state.getPosition();
            if (playing) at += (long) ((SystemClock.elapsedRealtime() - state.getLastPositionUpdateTime()) * state.getPlaybackSpeed());
            bar.setProgress((int) Math.max(0, Math.min(1000, at * 1000 / long_)));
            bar.setVisibility(View.VISIBLE);
        } else bar.setVisibility(View.GONE);
        play.setText(playing ? "\u23F8\uFE0E" : "\u25B6\uFE0E");
        if (showing) handler.postDelayed(tick, playing ? 1000 : 3000);
    }
}
