import os
import sys
import pathlib
import django
# Ensure project root on sys.path so `core.settings` can be imported
proj_root = str(pathlib.Path(__file__).resolve().parents[1])
if proj_root not in sys.path:
    sys.path.insert(0, proj_root)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
django.setup()

from django.contrib.auth.models import User
from repository.models import ResearchPaper, FacultyProfile
from django.test import Client

print('Searching for paper with "quantum" in title...')
paper = ResearchPaper.objects.filter(title__icontains='quantum').first()
if not paper:
    print('No matching paper found.')
else:
    print('Found paper:', paper.pk, paper.title, 'allow_download=', paper.allow_download)

# Create or get test user
username = 'tester_nonowner'
password = 'TestPass123'
user, created = User.objects.get_or_create(username=username)
if created:
    user.set_password(password)
    user.save()
    print('Created test user', username)
else:
    print('Test user exists')

fp, _ = FacultyProfile.objects.get_or_create(user=user, defaults={'department': 'Test', 'is_reviewer': False})

client = Client()
# Use POST to the login URL to satisfy Axes authenticate backend expecting a request
login_resp = client.post('/login/', {'username': username, 'password': password}, follow=True)
logged_in = login_resp.status_code == 200 and login_resp.wsgi_request.user.is_authenticated
print('Logged in as tester (via POST):', logged_in)

# Fetch dashboard
resp = client.get('/')
print('Dashboard GET status:', resp.status_code)
if paper:
    # Check for download link
    download_path = f'/papers/{paper.pk}/download/'
    body = resp.content.decode('utf-8')
    contains_link = download_path in body
    print('Download link present on dashboard for tester:', contains_link)
    # Try to download
    resp2 = client.get(download_path)
    print('Download endpoint status for tester:', resp2.status_code)
    if resp2.status_code == 200:
        print('Download appears accessible (200).')
    else:
        print('Download request returned:', resp2.status_code)

    # Now simulate an HTMX load (which the real dashboard uses to populate results)
    hx_resp = client.get('/', HTTP_HX_REQUEST='true')
    print('HTMX dashboard GET status:', hx_resp.status_code)
    hx_body = hx_resp.content.decode('utf-8')
    hx_contains_link = download_path in hx_body
    print('Download link present in HTMX results for tester:', hx_contains_link)
