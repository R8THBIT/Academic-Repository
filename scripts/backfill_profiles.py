import os
import sys

PROJECT_DIR = os.path.dirname(os.path.dirname(__file__))
sys.path.append(PROJECT_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

import django

django.setup()

from django.contrib.auth.models import User

from repository.models import FacultyProfile


created = []
for user in User.objects.all():
    _, was_created = FacultyProfile.objects.get_or_create(
        user=user,
        defaults={'department': 'Unassigned', 'is_reviewer': False},
    )
    if was_created:
        created.append(user.username)

print('Backfilled profiles:', created)
print('Total users:', User.objects.count())
print('Total profiles:', FacultyProfile.objects.count())
