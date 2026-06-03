from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import FacultyProfile


@receiver(post_save, sender=User)
def create_faculty_profile(sender, instance, created, **kwargs):
    if created:
        FacultyProfile.objects.get_or_create(
            user=instance,
            defaults={
                'department': 'Unassigned',
                'is_reviewer': False,
            },
        )
