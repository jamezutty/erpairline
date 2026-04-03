from .models import Notification


def create_notification(
    user,
    title,
    message,
    notification_type='SYSTEM',
    related_object_type=None,
    related_object_id=None
):
    return Notification.objects.create(
        user=user,
        title=title,
        message=message,
        notification_type=notification_type,
        related_object_type=related_object_type,
        related_object_id=related_object_id,
    )