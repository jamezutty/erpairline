from .models import Notification


def notification_count(request):
    """
    Injects 'unread_notifications_count' into every template context
    so the navbar bell badge always shows the live unread count.
    """
    if request.user.is_authenticated:
        count = Notification.objects.filter(
            user=request.user,
            is_read=False
        ).count()
        return {'unread_notifications_count': count}
    return {'unread_notifications_count': 0}
