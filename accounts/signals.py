from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import User

from .models import UserProfile


@receiver(post_save, sender=User)
def create_user_profile_for_superuser(sender, instance, created, **kwargs):
    if created and instance.is_superuser:
        UserProfile.objects.get_or_create(
            user=instance,
            defaults={
                'role': 'ADMIN',
                'is_approved': True,
                'is_blocked': False,
            }
        )