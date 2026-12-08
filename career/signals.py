from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import CustomUser, Progress, UserProfile


@receiver(post_save, sender=CustomUser)
def ensure_user_related_records(sender, instance, created, **kwargs):
    """Ensure every user has a UserProfile and Progress record."""
    if created:
        UserProfile.objects.get_or_create(user=instance)
        Progress.objects.get_or_create(user=instance)
