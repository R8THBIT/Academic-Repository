import os
import sys
from datetime import date

from django.core.files.base import ContentFile

PROJECT_DIR = os.path.dirname(os.path.dirname(__file__))
sys.path.append(PROJECT_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

import django

django.setup()

from django.contrib.auth import get_user_model

from repository.models import Credential, Dataset, FacultyProfile

User = get_user_model()

admin_user = User.objects.filter(username='admin').first()
if admin_user is None:
    raise SystemExit('Admin user not found. Run scripts/create_users.py first.')

admin_profile, _ = FacultyProfile.objects.get_or_create(
    user=admin_user,
    defaults={'department': 'Administration', 'is_reviewer': True},
)
if not admin_profile.is_reviewer:
    admin_profile.is_reviewer = True
    admin_profile.department = admin_profile.department or 'Administration'
    admin_profile.save(update_fields=['department', 'is_reviewer'])

seed_dataset, created_dataset = Dataset.objects.get_or_create(
    owner=admin_profile,
    title='Administrative Research Dataset',
    defaults={},
)
if created_dataset and not seed_dataset.data_file:
    csv_content = (
        'research_id,title,department,status\n'
        'ADM-001,Annual Research Summary,Administration,approved\n'
        'ADM-002,Faculty Activity Log,Administration,approved\n'
    )
    seed_dataset.data_file.save(
        'administrative-research-dataset.csv',
        ContentFile(csv_content.encode('utf-8')),
        save=True,
    )

seed_credential, created_credential = Credential.objects.get_or_create(
    owner=admin_profile,
    title='Administrative Access Certificate',
    defaults={
        'issuer': 'Secure Academic Repository',
        'issued_at': date(2026, 6, 3),
    },
)
if created_credential and not seed_credential.credential_file:
    pdf_bytes = (
        b'%PDF-1.4\n'
        b'1 0 obj<<>>endobj\n'
        b'2 0 obj<<>>endobj\n'
        b'trailer<<>>\n'
        b'%%EOF\n'
    )
    seed_credential.credential_file.save(
        'administrative-access-certificate.pdf',
        ContentFile(pdf_bytes),
        save=True,
    )

print('Admin profile:', admin_profile.user.username)
print('Dataset:', seed_dataset.title, 'created' if created_dataset else 'exists')
print('Credential:', seed_credential.title, 'created' if created_credential else 'exists')
