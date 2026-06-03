from django.contrib import admin
from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from .admin import ResearchPaperAdmin
from .models import FacultyProfile, ResearchPaper, Credential, VISIBILITY_REVIEWER
from .serializers import CustomTokenObtainPairSerializer, ResearchPaperSerializer
from .views import ResearchPaperViewSet


class RepositoryDatabaseTests(TestCase):

    def setUp(self):
        self.factory = APIRequestFactory()
        self.owner_user = User.objects.create_user(username='owner', password='pass12345')
        self.reviewer_user = User.objects.create_user(username='reviewer', password='pass12345')
        self.other_user = User.objects.create_user(username='other', password='pass12345')

        self.owner_profile, _ = FacultyProfile.objects.get_or_create(user=self.owner_user, defaults={'department': 'Physics', 'is_reviewer': False})
        self.reviewer_profile, _ = FacultyProfile.objects.get_or_create(user=self.reviewer_user, defaults={'department': 'Library', 'is_reviewer': True})
        self.other_profile, _ = FacultyProfile.objects.get_or_create(user=self.other_user, defaults={'department': 'Math', 'is_reviewer': False})

        self.reviewer_profile.is_reviewer = True
        self.reviewer_profile.save(update_fields=['is_reviewer'])
        self.reviewer_user = User.objects.get(pk=self.reviewer_user.pk)

        self.owner_paper = ResearchPaper.objects.create(
            owner=self.owner_profile,
            title='Owner Paper',
            abstract='Owner abstract',
            file='papers/owner-paper.pdf',
        )
        self.other_paper = ResearchPaper.objects.create(
            owner=self.other_profile,
            title='Other Paper',
            abstract='Other abstract',
            visibility=VISIBILITY_REVIEWER,
        )

    def test_token_includes_role_claim(self):
        token = CustomTokenObtainPairSerializer.get_token(self.reviewer_user)
        self.assertEqual(token['role'], 'reviewer')

    def test_new_user_has_faculty_profile_created(self):
        new_user = User.objects.create_user(username='new_user', password='pass12345', email='new@example.com')
        self.assertTrue(hasattr(new_user, 'facultyprofile'))
        self.assertEqual(new_user.facultyprofile.department, 'Unassigned')
        self.assertFalse(new_user.facultyprofile.is_reviewer)

    def test_profile_settings_can_update_email_and_department(self):
        self.owner_user.email = 'owner@example.com'
        self.owner_user.save(update_fields=['email'])
        self.owner_profile.department = 'Physics'
        self.owner_profile.save(update_fields=['department'])

        self.owner_user.email = 'updated-owner@example.com'
        self.owner_user.first_name = 'Updated'
        self.owner_user.last_name = 'Owner'
        self.owner_user.save(update_fields=['email', 'first_name', 'last_name'])

        self.owner_profile.department = 'Chemistry'
        self.owner_profile.save(update_fields=['department'])

        self.assertEqual(self.owner_user.email, 'updated-owner@example.com')
        self.assertEqual(self.owner_user.first_name, 'Updated')
        self.assertEqual(self.owner_profile.department, 'Chemistry')

    def test_mine_queryset_returns_only_own_papers(self):
        queryset = ResearchPaper.objects.mine(self.owner_user)
        self.assertQuerySetEqual(queryset, ['Owner Paper'], transform=str)

    def test_visible_queryset_returns_reviewer_visible_papers(self):
        queryset = ResearchPaper.objects.visible_to(self.reviewer_user)
        self.assertQuerySetEqual(queryset, ['Other Paper'], transform=str)

    def test_other_user_cannot_update_owner_paper(self):
        request = self.factory.patch('/api/papers/1/', {'title': 'Changed'}, format='json')
        force_authenticate(request, user=self.other_user)

        view = ResearchPaperViewSet.as_view({'patch': 'partial_update'})
        response = view(request, pk=self.owner_paper.pk)

        self.assertEqual(response.status_code, 404)

    def test_basic_request_hides_pdf_link(self):
        request = self.factory.get('/')
        request.user = self.other_user

        serializer = ResearchPaperSerializer(self.owner_paper, context={'request': request})
        self.assertEqual(serializer.data['pdf_file'], 'HIDDEN: Premium Reviewer Token Required')
        self.assertEqual(serializer.data['file'], 'HIDDEN: Premium Reviewer Token Required')

    def test_reviewer_request_reveals_pdf_link(self):
        request = self.factory.get('/')
        request.user = self.reviewer_user

        serializer = ResearchPaperSerializer(self.owner_paper, context={'request': request})
        self.assertIn('papers/owner-paper.pdf', serializer.data['pdf_file'])
        self.assertIn('papers/owner-paper.pdf', serializer.data['file'])

    def test_bulk_update_requires_reviewer(self):
        request = self.factory.patch('/api/papers/bulk_update/', [{'id': self.owner_paper.pk, 'visibility': 'public'}], format='json')
        force_authenticate(request, user=self.other_user)

        view = ResearchPaperViewSet.as_view({'patch': 'bulk_update'})
        response = view(request)

        self.assertEqual(response.status_code, 403)

    def test_reviewer_can_bulk_update_papers(self):
        request = self.factory.patch('/api/papers/bulk_update/', [{'id': self.owner_paper.pk, 'visibility': 'public'}], format='json')
        force_authenticate(request, user=self.reviewer_user)

        view = ResearchPaperViewSet.as_view({'patch': 'bulk_update'})
        response = view(request)

        self.assertEqual(response.status_code, 200)
        self.owner_paper.refresh_from_db()
        self.assertEqual(self.owner_paper.visibility, 'public')

    def test_admin_registers_research_paper_model(self):
        self.assertIsInstance(admin.site._registry[ResearchPaper], ResearchPaperAdmin)

    def test_bulk_replace_coauthors_uses_database_relationship(self):
        self.owner_paper.replace_coauthors([
            {'name': 'Co One', 'institution': 'A University'},
            {'name': 'Co Two', 'institution': 'B University'},
        ])

        self.assertEqual(self.owner_paper.co_authors.count(), 2)

    def test_credential_table_is_available(self):
        credential = Credential.objects.create(owner=self.owner_profile, title='PhD', issuer='State University')
        self.assertEqual(str(credential), 'PhD')
