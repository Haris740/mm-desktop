package in.mm.launcher;

import android.service.notification.NotificationListenerService;

/* Android only tells an app what is playing if it has notification access.
   This service is that access and nothing else: it never looks at a notification. */
public class MediaAccess extends NotificationListenerService {}
