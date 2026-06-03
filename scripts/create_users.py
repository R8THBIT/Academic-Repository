import os
import sys

PROJECT_DIR = os.path.dirname(os.path.dirname(__file__))
sys.path.append(PROJECT_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
import django
django.setup()

from django.contrib.auth import get_user_model

User = get_user_model()

accounts = [
    ("Burgos", "noah12345", False),
    ("Maceda", "ash12345", False),
    ("Okeke", "yll12345", False),
    ("Calora", "alfred12345", False),
    ("Recto", "ruby12345", False),
    ("admin", "len12345", True),
]

created = []
skipped = []
for username, password, is_admin in accounts:
    if User.objects.filter(username=username).exists():
        skipped.append(username)
        continue
    if is_admin:
        user = User.objects.create_superuser(username=username, password=password, email="")
    else:
        user = User.objects.create_user(username=username, password=password)
    created.append(username)

print("Created users:", created)
print("Skipped (already existed):", skipped)
