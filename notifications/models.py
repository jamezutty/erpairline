from django.db import models


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


NOTIFICATION_TYPE_CHOICES = (
    ('BOOKING', 'Booking'),
    ('REFUND', 'Refund'),
    ('FLIGHT', 'Flight'),
    ('COMMISSION', 'Commission'),
    ('CREDIT', 'Credit'),
    ('SYSTEM', 'System'),
)


class Notification(TimeStampedModel):
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=255)
    message = models.TextField()
    notification_type = models.CharField(max_length=20, choices=NOTIFICATION_TYPE_CHOICES, default='SYSTEM')
    is_read = models.BooleanField(default=False)
    related_object_type = models.CharField(max_length=50, blank=True, null=True)
    related_object_id = models.PositiveIntegerField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.title}"