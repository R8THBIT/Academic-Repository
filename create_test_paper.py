#!/usr/bin/env python
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
django.setup()

from django.contrib.auth.models import User
from repository.models import FacultyProfile, ResearchPaper

# Get or create profile for testadmin
user = User.objects.get(username='testadmin')
profile, created = FacultyProfile.objects.get_or_create(user=user)

# Create a test paper
paper = ResearchPaper.objects.create(
    title="Test Research Paper on Machine Learning",
    abstract="This is a test abstract for a research paper on machine learning and AI applications.",
    owner=profile,
    allow_download=True
)
print(f"Created paper: {paper.title}")
print(f"Paper ID: {paper.id}")
