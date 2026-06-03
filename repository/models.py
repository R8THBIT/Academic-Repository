from django.contrib.auth.models import User
from django.db import models


VISIBILITY_PUBLIC = 'public'
VISIBILITY_REVIEWER = 'reviewer'
VISIBILITY_PRIVATE = 'private'

VISIBILITY_CHOICES = [
    (VISIBILITY_PUBLIC, 'Public'),
    (VISIBILITY_REVIEWER, 'Reviewer only'),
    (VISIBILITY_PRIVATE, 'Private'),
]


def get_user_profile(user):
    return getattr(user, 'facultyprofile', None)


def can_access_visible_item(user, owner_profile, visibility, content_type='generic'):
    if user and user.is_staff:
        return True

    if not user or not user.is_authenticated:
        return visibility == VISIBILITY_PUBLIC

    profile = get_user_profile(user)
    if profile and profile == owner_profile:
        return True

    if visibility == VISIBILITY_PUBLIC:
        return True

    if content_type == 'paper':
        return bool(profile and profile.is_reviewer)

    if visibility == VISIBILITY_REVIEWER:
        return bool(profile and profile.is_reviewer)

    return False


class FacultyProfileQuerySet(models.QuerySet):
    def reviewers(self):
        return self.filter(is_reviewer=True)


class ResearchPaperQuerySet(models.QuerySet):
    def mine(self, user):
        if not user or not user.is_authenticated:
            return self.none()

        profile = getattr(user, 'facultyprofile', None)
        if profile is None:
            return self.none()

        return self.filter(owner=profile)

    def visible_to(self, user):
        if user and user.is_staff:
            return self.all()

        public_items = self.filter(visibility=VISIBILITY_PUBLIC)

        if not user or not user.is_authenticated:
            return public_items

        profile = get_user_profile(user)
        if profile and profile.is_reviewer:
            return (public_items | self.filter(visibility=VISIBILITY_REVIEWER) | self.mine(user)).distinct()

        return (public_items | self.mine(user)).distinct()


class DatasetQuerySet(models.QuerySet):
    def mine(self, user):
        if not user or not user.is_authenticated:
            return self.none()

        profile = getattr(user, 'facultyprofile', None)
        if profile is None:
            return self.none()

        return self.filter(owner=profile)

    def visible_to(self, user):
        if user and user.is_staff:
            return self.all()

        public_items = self.filter(visibility=VISIBILITY_PUBLIC)

        if not user or not user.is_authenticated:
            return public_items

        profile = get_user_profile(user)
        if profile and profile.is_reviewer:
            return (public_items | self.filter(visibility=VISIBILITY_REVIEWER) | self.mine(user)).distinct()

        return (public_items | self.mine(user)).distinct()


class CredentialQuerySet(models.QuerySet):
    def mine(self, user):
        if not user or not user.is_authenticated:
            return self.none()

        profile = getattr(user, 'facultyprofile', None)
        if profile is None:
            return self.none()

        return self.filter(owner=profile)

    def visible_to(self, user):
        if user and user.is_staff:
            return self.all()

        public_items = self.filter(visibility=VISIBILITY_PUBLIC)

        if not user or not user.is_authenticated:
            return public_items

        profile = get_user_profile(user)
        if profile and profile.is_reviewer:
            return (public_items | self.filter(visibility=VISIBILITY_REVIEWER) | self.mine(user)).distinct()

        return (public_items | self.mine(user)).distinct()


class FacultyProfile(models.Model):
    objects = FacultyProfileQuerySet.as_manager()

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    department = models.CharField(max_length=100)
    is_reviewer = models.BooleanField(default=False, help_text="Designates if this user has premium reviewer access.")

    def __str__(self):
        return self.user.username

    @property
    def role(self):
        return 'reviewer' if self.is_reviewer else 'basic'


class ResearchPaper(models.Model):
    objects = ResearchPaperQuerySet.as_manager()

    owner = models.ForeignKey(FacultyProfile, on_delete=models.CASCADE, related_name='papers')
    title = models.CharField(max_length=255)
    abstract = models.TextField()
    visibility = models.CharField(max_length=20, choices=VISIBILITY_CHOICES, default=VISIBILITY_PRIVATE)
    file = models.FileField(upload_to='papers/', blank=True, null=True)
    allow_download = models.BooleanField(default=True, help_text='If false, the file is read-only and cannot be downloaded by non-owners.')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', 'title']
        indexes = [
            models.Index(fields=['owner', '-created_at']),
            models.Index(fields=['title']),
        ]

    def __str__(self):
        return self.title

    def replace_coauthors(self, coauthor_rows):
        self.co_authors.all().delete()
        if not coauthor_rows:
            return

        CoAuthor.objects.bulk_create(
            [CoAuthor(paper=self, **coauthor_row) for coauthor_row in coauthor_rows]
        )


class CoAuthor(models.Model):
    paper = models.ForeignKey(ResearchPaper, on_delete=models.CASCADE, related_name='co_authors')
    name = models.CharField(max_length=150)
    institution = models.CharField(max_length=150)

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['paper', 'name', 'institution'], name='unique_coauthor_per_paper'),
        ]

    def __str__(self):
        return f"{self.name} ({self.paper.title})"


class Dataset(models.Model):
    objects = DatasetQuerySet.as_manager()

    owner = models.ForeignKey(FacultyProfile, on_delete=models.CASCADE, related_name='datasets')
    title = models.CharField(max_length=255)
    visibility = models.CharField(max_length=20, choices=VISIBILITY_CHOICES, default=VISIBILITY_PRIVATE)
    data_file = models.FileField(upload_to='datasets/', blank=True, null=True)
    allow_download = models.BooleanField(default=True, help_text='If false, the data file is read-only and cannot be downloaded by non-owners.')

    class Meta:
        ordering = ['title']
        indexes = [
            models.Index(fields=['owner', 'title']),
        ]

    def __str__(self):
        return self.title


class Credential(models.Model):
    objects = CredentialQuerySet.as_manager()

    owner = models.ForeignKey(FacultyProfile, on_delete=models.CASCADE, related_name='credentials')
    title = models.CharField(max_length=255)
    issuer = models.CharField(max_length=255, blank=True)
    visibility = models.CharField(max_length=20, choices=VISIBILITY_CHOICES, default=VISIBILITY_PRIVATE)
    credential_file = models.FileField(upload_to='credentials/', blank=True, null=True)
    allow_download = models.BooleanField(default=True, help_text='If false, the credential file is read-only and cannot be downloaded by non-owners.')
    issued_at = models.DateField(blank=True, null=True)

    class Meta:
        ordering = ['-issued_at', 'title']
        indexes = [
            models.Index(fields=['owner', 'title']),
        ]

    def __str__(self):
        return self.title


class AuditEntry(models.Model):
    ACTION_CHOICES = [
        ('edit', 'Edit'),
        ('delete', 'Delete'),
        ('download', 'Download'),
        ('permission_denied', 'Permission Denied'),
        ('login', 'Login'),
        ('other', 'Other'),
    ]

    timestamp = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=50, choices=ACTION_CHOICES, default='other')
    object_type = models.CharField(max_length=50, blank=True)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    success = models.BooleanField(default=True)
    ip_address = models.CharField(max_length=45, blank=True)
    description = models.TextField(blank=True)
    metadata = models.JSONField(blank=True, null=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        user_label = self.user.username if self.user else 'anonymous'
        target = f'{self.object_type}:{self.object_id}' if self.object_type and self.object_id else 'global'
        return f'[{self.timestamp}] {self.action} by {user_label} on {target}'