import logging

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404, FileResponse, StreamingHttpResponse
import mimetypes
import requests
import os
from django.shortcuts import get_object_or_404, redirect, render

from rest_framework import decorators, response, status, throttling, viewsets
from rest_framework.permissions import IsAuthenticatedOrReadOnly
from rest_framework_simplejwt.views import TokenObtainPairView

from .forms import CredentialForm, DatasetForm, ProfileSettingsForm
from .models import AuditEntry, CoAuthor, Credential, Dataset, FacultyProfile, ResearchPaper, can_access_visible_item, VISIBILITY_PUBLIC
from .permissions import IsOwnerOrManager
from .serializers import CustomTokenObtainPairSerializer, ResearchPaperSerializer


logger = logging.getLogger('security')


def _get_client_ip(request):
    if not request:
        return ''
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '')


def _audit(request, action, obj=None, success=True, description='', metadata=None):
    user = getattr(request, 'user', None)
    object_type = obj._meta.model_name if obj is not None else ''
    object_id = getattr(obj, 'pk', None) if obj is not None else None
    ip_address = _get_client_ip(request)
    username = getattr(user, 'username', 'anonymous') if user else 'anonymous'

    log_message = (
        f"action={action} user={username} object={object_type}:{object_id} "
        f"success={success} ip={ip_address} desc={description}"
    )
    if success:
        logger.info(log_message)
    else:
        logger.warning(log_message)

    try:
        AuditEntry.objects.create(
            user=user if user and getattr(user, 'is_authenticated', False) else None,
            action=action,
            object_type=object_type,
            object_id=object_id,
            success=success,
            ip_address=ip_address,
            description=description or '',
            metadata=metadata or {},
        )
    except Exception:
        logger.exception('Failed to save audit entry')


class CustomTokenObtainPairView(TokenObtainPairView):
    """Issues JWTs with the user's access role embedded."""

    serializer_class = CustomTokenObtainPairSerializer


class SecureDownloadThrottle(throttling.UserRateThrottle):
    """Limits document download API requests to protect server bandwidth."""

    rate = '10/minute'


class ResearchPaperViewSet(viewsets.ModelViewSet):
    """CRUD API for academic research papers with reviewer-aware visibility."""

    queryset = ResearchPaper.objects.select_related('owner', 'owner__user').prefetch_related('co_authors')
    serializer_class = ResearchPaperSerializer
    permission_classes = [IsAuthenticatedOrReadOnly, IsOwnerOrManager]
    throttle_classes = [SecureDownloadThrottle]

    def get_queryset(self):
        return ResearchPaper.objects.visible_to(self.request.user).select_related('owner', 'owner__user').prefetch_related('co_authors')

    @decorators.action(detail=False, methods=['get'])
    def mine(self, request):
        queryset = ResearchPaper.objects.mine(request.user).select_related('owner', 'owner__user').prefetch_related('co_authors')
        serializer = self.get_serializer(queryset, many=True)
        return response.Response(serializer.data)

    @decorators.action(detail=False, methods=['get'], url_path='all-papers')
    def all_papers(self, request):
        profile = getattr(request.user, 'facultyprofile', None)
        if not request.user.is_authenticated or not profile or (not profile.is_reviewer and not request.user.is_staff):
            return response.Response({'detail': 'Reviewer access required.'}, status=status.HTTP_403_FORBIDDEN)

        queryset = ResearchPaper.objects.all().select_related('owner', 'owner__user').prefetch_related('co_authors')
        serializer = self.get_serializer(queryset, many=True)
        return response.Response(serializer.data)

    @decorators.action(detail=False, methods=['post'])
    def bulk_create(self, request):
        profile = getattr(request.user, 'facultyprofile', None)
        if not request.user.is_authenticated or profile is None:
            return response.Response({'detail': 'Authentication required.'}, status=status.HTTP_401_UNAUTHORIZED)

        papers = request.data if isinstance(request.data, list) else request.data.get('papers', [])
        if not isinstance(papers, list) or not papers:
            return response.Response({'detail': 'Provide a non-empty list of papers.'}, status=status.HTTP_400_BAD_REQUEST)

        created = []
        for paper_payload in papers:
            serializer = self.get_serializer(data=paper_payload)
            serializer.is_valid(raise_exception=True)
            instance = serializer.save(owner=profile)
            # If staff created the paper and did not explicitly set visibility,
            # default to public so other users can see it unless made private.
            if request.user.is_staff and not serializer.validated_data.get('visibility'):
                instance.visibility = VISIBILITY_PUBLIC
                instance.save(update_fields=['visibility'])
            created.append(instance)

        output = self.get_serializer(created, many=True)
        return response.Response(output.data, status=status.HTTP_201_CREATED)

    @decorators.action(detail=False, methods=['patch'], url_path='bulk_update')
    def bulk_update(self, request):
        profile = getattr(request.user, 'facultyprofile', None)
        if not request.user.is_authenticated or profile is None or (not profile.is_reviewer and not request.user.is_staff):
            return response.Response({'detail': 'Reviewer access required.'}, status=status.HTTP_403_FORBIDDEN)

        updates = request.data if isinstance(request.data, list) else request.data.get('papers', [])
        if not isinstance(updates, list) or not updates:
            return response.Response({'detail': 'Provide a list of paper updates.'}, status=status.HTTP_400_BAD_REQUEST)

        updated = []
        for payload in updates:
            paper_id = payload.get('id')
            if not paper_id:
                return response.Response({'detail': 'Each update must include an id.'}, status=status.HTTP_400_BAD_REQUEST)

            paper = get_object_or_404(ResearchPaper, pk=paper_id)
            if not _can_manage(request.user, paper.owner):
                return response.Response({'detail': 'You do not have permission to update this paper.'}, status=status.HTTP_403_FORBIDDEN)

            serializer = self.get_serializer(paper, data=payload, partial=True)
            serializer.is_valid(raise_exception=True)
            updated.append(serializer.save())

        return response.Response(self.get_serializer(updated, many=True).data)

    def perform_create(self, serializer):
        profile, _ = FacultyProfile.objects.get_or_create(
            user=self.request.user,
            defaults={'department': 'Unassigned', 'is_reviewer': False},
        )
        instance = serializer.save(owner=profile)
        # If a staff user created via the API and didn't supply visibility, default to public
        try:
            provided_visibility = serializer.validated_data.get('visibility')
        except Exception:
            provided_visibility = None

        if self.request.user.is_staff and not provided_visibility:
            instance.visibility = VISIBILITY_PUBLIC
            instance.save(update_fields=['visibility'])


def _get_profile(user):
    profile, _ = FacultyProfile.objects.get_or_create(
        user=user,
        defaults={'department': 'Unassigned', 'is_reviewer': False},
    )
    return profile


def _can_manage(user, owner_profile):
    profile = getattr(user, 'facultyprofile', None)
    return bool(user.is_staff or profile == owner_profile)


def _can_download(user, obj, kind):
    profile = getattr(user, 'facultyprofile', None)
    is_owner = profile is not None and profile == getattr(obj, 'owner', None)
    is_reviewer = bool(profile and profile.is_reviewer)

    if user and user.is_staff:
        return True

    # Owner can always download
    if is_owner:
        return True

    # Reviewers can download
    if is_reviewer:
        return True

    # If the owner explicitly allowed downloads, allow any authenticated user.
    if getattr(obj, 'allow_download', False):
        return bool(user and getattr(user, 'is_authenticated', False))

    # Otherwise fall back to visibility-based access control
    return can_access_visible_item(
        user,
        obj.owner,
        getattr(obj, 'visibility', None),
        content_type=kind,
    )


def _log_download(user, kind, obj):
    logger.info(
        '%s_download user=%s object_id=%s owner=%s',
        kind,
        getattr(user, 'username', 'anonymous'),
        obj.pk,
        getattr(getattr(obj, 'owner', None), 'user', None),
    )


def _download_file(user, obj, file_field_name, kind, request=None):
    if not _can_download(user, obj, kind):
        if request is not None:
            _audit(request, f'{kind}_download', obj=obj, success=False, description='Access denied or insufficient role')
        raise PermissionDenied('You do not have permission to access this file.')

    file_field = getattr(obj, file_field_name)
    if not file_field:
        raise Http404('No file has been uploaded for this record.')

    _log_download(user, kind, obj)
    if request is not None:
        _audit(request, f'{kind}_download', obj=obj, success=True, description='Download granted')

    # If storage exposes a local path, return a FileResponse with attachment
    try:
        local_path = file_field.path
    except Exception:
        local_path = None

    filename = getattr(file_field, 'name', None) or f'{kind}-{obj.pk}'

    if local_path and os.path.exists(local_path):
        content_type, _ = mimetypes.guess_type(local_path)
        response = FileResponse(open(local_path, 'rb'), as_attachment=True, filename=os.path.basename(filename))
        if content_type:
            response['Content-Type'] = content_type
        return response

    # Fallback: attempt to stream from remote URL (Cloudinary or other remote storage)
    remote_url = getattr(file_field, 'url', None)
    if not remote_url:
        raise Http404('File URL not available.')

    try:
        r = requests.get(remote_url, stream=True, timeout=15)
        r.raise_for_status()
    except Exception:
        # As a last resort, redirect to the URL so the browser can handle it
        return redirect(remote_url)

    content_type = r.headers.get('Content-Type', 'application/octet-stream')
    response = StreamingHttpResponse(r.iter_content(chunk_size=8192), content_type=content_type)
    response['Content-Length'] = r.headers.get('Content-Length', '')
    response['Content-Disposition'] = f'attachment; filename="{os.path.basename(filename)}"'
    return response


def repository_dashboard(request):
    """Personal Dashboard (My Portfolio) - shows only the logged-in user's assets."""
    if not request.user.is_authenticated:
        return render(request, 'repository/dashboard.html', {
            'dashboard_mode': 'public',
            'is_authenticated': False,
        })

    profile = getattr(request.user, 'facultyprofile', None)
    if profile is None:
        profile = _get_profile(request.user)

    query = request.GET.get('search_query', '').strip()

    # HTMX search: filter only user's own papers
    if request.headers.get('HX-Request'):
        user_papers = ResearchPaper.objects.filter(owner=profile).select_related('owner', 'owner__user').prefetch_related('co_authors')
        
        if query:
            user_papers = user_papers.filter(
                Q(title__icontains=query) |
                Q(abstract__icontains=query) |
                Q(co_authors__name__icontains=query)
            ).distinct()

        return render(request, 'repository/partials/results.html', {
            'recent_papers': user_papers[:10],
            'is_reviewer': getattr(profile, 'is_reviewer', False) or request.user.is_staff,
        })

    # Initial page load: show only user's own assets
    user_papers = ResearchPaper.objects.filter(owner=profile).select_related('owner', 'owner__user').prefetch_related('co_authors')
    user_datasets = Dataset.objects.filter(owner=profile)
    user_credentials = Credential.objects.filter(owner=profile)

    # Build lists with download permission flags
    recent_papers = user_papers[:5]
    recent_datasets = []
    for d in user_datasets[:5]:
        can_download = _can_download(request.user, d, 'dataset')
        recent_datasets.append({'obj': d, 'can_download': can_download})

    recent_credentials = []
    for c in user_credentials[:5]:
        can_download = _can_download(request.user, c, 'credential')
        recent_credentials.append({'obj': c, 'can_download': can_download})

    context = {
        'user': request.user.username,
        'profile': profile,
        'role': profile.role,
        'is_reviewer': profile.is_reviewer or request.user.is_staff,
        'counts': {
            'papers': user_papers.count(),
            'datasets': user_datasets.count(),
            'credentials': user_credentials.count(),
        },
        'recent_papers': recent_papers,
        'recent_datasets': recent_datasets,
        'recent_credentials': recent_credentials,
        'dashboard_mode': 'authenticated',
        'is_authenticated': True,
        'view_type': 'personal',
    }

    return render(request, 'repository/dashboard.html', context)


def global_repository(request):
    """Global Repository (Explore) - shows all discoverable papers for browsing."""
    profile = getattr(request.user, 'facultyprofile', None) if request.user.is_authenticated else None
    query = request.GET.get('search_query', '').strip()
    department_filter = request.GET.get('department', '').strip()

    # HTMX search: get all visible papers matching filters
    if request.headers.get('HX-Request'):
        visible_papers = ResearchPaper.objects.visible_to(request.user).select_related('owner', 'owner__user').prefetch_related('co_authors')
        
        if query:
            visible_papers = visible_papers.filter(
                Q(title__icontains=query) |
                Q(abstract__icontains=query) |
                Q(owner__user__username__icontains=query) |
                Q(owner__user__first_name__icontains=query) |
                Q(owner__user__last_name__icontains=query) |
                Q(co_authors__name__icontains=query)
            ).distinct()

        if department_filter:
            visible_papers = visible_papers.filter(owner__department=department_filter)

        return render(request, 'repository/partials/results.html', {
            'recent_papers': visible_papers[:10],
            'is_reviewer': (profile and getattr(profile, 'is_reviewer', False)) or (request.user.is_staff if request.user.is_authenticated else False),
        })

    # Initial page load: show all discoverable papers
    visible_papers = ResearchPaper.objects.visible_to(request.user).select_related('owner', 'owner__user').prefetch_related('co_authors')
    visible_datasets = Dataset.objects.visible_to(request.user)
    visible_credentials = Credential.objects.visible_to(request.user)

    # Get unique departments for filter dropdown
    departments = FacultyProfile.objects.filter(
        papers__in=ResearchPaper.objects.visible_to(request.user)
    ).values_list('department', flat=True).distinct().order_by('department')

    # Build lists with download permission flags
    recent_papers = visible_papers[:5]
    recent_datasets = []
    for d in visible_datasets[:5]:
        can_download = _can_download(request.user, d, 'dataset')
        recent_datasets.append({'obj': d, 'can_download': can_download})

    recent_credentials = []
    for c in visible_credentials[:5]:
        can_download = _can_download(request.user, c, 'credential')
        recent_credentials.append({'obj': c, 'can_download': can_download})

    context = {
        'profile': profile,
        'is_reviewer': (profile and (profile.is_reviewer or request.user.is_staff)) if request.user.is_authenticated else False,
        'counts': {
            'papers': visible_papers.count(),
            'datasets': visible_datasets.count(),
            'credentials': visible_credentials.count(),
        },
        'recent_papers': recent_papers,
        'recent_datasets': recent_datasets,
        'recent_credentials': recent_credentials,
        'dashboard_mode': 'authenticated',
        'is_authenticated': request.user.is_authenticated,
        'view_type': 'global',
        'departments': departments,
    }

    return render(request, 'repository/global_repository.html', context)


@login_required
def add_paper(request):
    if request.method == 'POST':
        title = request.POST.get('title')
        abstract = request.POST.get('abstract')
        visibility = request.POST.get('visibility', ResearchPaper._meta.get_field('visibility').default)
        uploaded_file = request.FILES.get('file')
        co_author_names = request.POST.getlist('co_author_names[]')
        allow_download = request.POST.get('allow_download') == 'on'

        profile = getattr(request.user, 'facultyprofile', None) or _get_profile(request.user)
        paper = ResearchPaper.objects.create(
            title=title,
            abstract=abstract,
            visibility=visibility,
            file=uploaded_file,
            allow_download=allow_download,
            owner=profile,
        )

        for name in co_author_names:
            if name.strip():
                CoAuthor.objects.create(paper=paper, name=name.strip())

        _audit(request, 'add_paper', obj=paper, success=True, description='Paper added successfully')
        return redirect('repository:dashboard')

    return render(request, 'repository/add_paper.html')


@login_required
def add_coauthor_row(request):
    return render(request, 'repository/partials/coauthor_input.html')


@login_required
def edit_paper(request, pk):
    paper = get_object_or_404(ResearchPaper, pk=pk)
    profile = getattr(request.user, 'facultyprofile', None)

    if not profile or not _can_manage(request.user, paper.owner):
        _audit(request, 'edit_paper', obj=paper, success=False, description='Permission denied for edit')
        raise PermissionDenied('You do not have permission to edit this record.')

    if request.method == 'POST':
        paper.title = request.POST.get('title')
        paper.abstract = request.POST.get('abstract')
        paper.visibility = request.POST.get('visibility', paper.visibility)

        uploaded_file = request.FILES.get('file')
        remove_file = request.POST.get('remove_file') == 'on'

        if uploaded_file or remove_file:
            if paper.file:
                paper.file.delete(save=False)
                paper.file = None

        if uploaded_file:
            paper.file = uploaded_file

        # allow_download checkbox
        paper.allow_download = request.POST.get('allow_download') == 'on'

        paper.save()

        co_author_names = request.POST.getlist('co_author_names[]')
        paper.co_authors.all().delete()
        for name in co_author_names:
            if name.strip():
                CoAuthor.objects.create(paper=paper, name=name.strip())

        _audit(request, 'edit_paper', obj=paper, success=True, description='Paper edited successfully')
        return redirect('repository:dashboard')

    return render(request, 'repository/edit_paper.html', {'paper': paper})


@login_required
def delete_paper(request, pk):
    paper = get_object_or_404(ResearchPaper, pk=pk)
    profile = getattr(request.user, 'facultyprofile', None)

    if not profile or not _can_manage(request.user, paper.owner):
        _audit(request, 'delete_paper', obj=paper, success=False, description='Permission denied for delete')
        raise PermissionDenied('You do not have permission to delete this record.')

    if request.method == 'POST':
        paper.delete()
        _audit(request, 'delete_paper', obj=paper, success=True, description='Paper deleted successfully')
        return redirect('repository:dashboard')

    return render(request, 'repository/paper_confirm_delete.html', {'paper': paper})


def download_paper(request, pk):
    paper = get_object_or_404(ResearchPaper, pk=pk)
    return _download_file(request.user, paper, 'file', 'paper', request=request)


@login_required
def add_dataset(request):
    profile = getattr(request.user, 'facultyprofile', None) or _get_profile(request.user)
    if request.method == 'POST':
        form = DatasetForm(request.POST, request.FILES)
        if form.is_valid():
            dataset = form.save(commit=False)
            dataset.owner = profile
            # Ensure default visibility is private unless user explicitly sets it
            visibility = form.cleaned_data.get('visibility')
            if not visibility:
                visibility = Dataset._meta.get_field('visibility').default
            dataset.visibility = visibility
            dataset.save()
            _audit(request, 'add_dataset', obj=dataset, success=True, description='Dataset added successfully')
            return redirect('repository:dashboard')
    else:
        form = DatasetForm()

    return render(request, 'repository/asset_form.html', {
        'form': form,
        'title': 'Add Dataset',
        'subtitle': 'Upload CSV, JSON, spreadsheet, or other data assets for the repository.',
        'submit_label': 'Save Dataset',
        'cancel_url': 'repository:dashboard',
    })


@login_required
def edit_dataset(request, pk):
    dataset = get_object_or_404(Dataset, pk=pk)
    if not _can_manage(request.user, dataset.owner):
        _audit(request, 'edit_dataset', obj=dataset, success=False, description='Permission denied for edit')
        raise PermissionDenied('You do not have permission to edit this record.')

    if request.method == 'POST':
        form = DatasetForm(request.POST, request.FILES, instance=dataset)
        if form.is_valid():
            form.save()
            _audit(request, 'edit_dataset', obj=dataset, success=True, description='Dataset edited successfully')
            return redirect('repository:dashboard')
    else:
        form = DatasetForm(instance=dataset)

    return render(request, 'repository/asset_form.html', {
        'form': form,
        'title': 'Edit Dataset',
        'subtitle': 'Update the dataset metadata or replace the uploaded file.',
        'submit_label': 'Save Changes',
        'cancel_url': 'repository:dashboard',
    })


@login_required
def delete_dataset(request, pk):
    dataset = get_object_or_404(Dataset, pk=pk)
    if not _can_manage(request.user, dataset.owner):
        _audit(request, 'delete_dataset', obj=dataset, success=False, description='Permission denied for delete')
        raise PermissionDenied('You do not have permission to delete this record.')

    if request.method == 'POST':
        dataset.delete()
        _audit(request, 'delete_dataset', obj=dataset, success=True, description='Dataset deleted successfully')
        return redirect('repository:dashboard')

    return render(request, 'repository/asset_confirm_delete.html', {
        'asset': dataset,
        'asset_label': 'dataset',
        'cancel_url': 'repository:dashboard',
    })


def download_dataset(request, pk):
    dataset = get_object_or_404(Dataset, pk=pk)
    return _download_file(request.user, dataset, 'data_file', 'dataset', request=request)


@login_required
def add_credential(request):
    profile = getattr(request.user, 'facultyprofile', None) or _get_profile(request.user)
    if request.method == 'POST':
        form = CredentialForm(request.POST, request.FILES)
        if form.is_valid():
            credential = form.save(commit=False)
            credential.owner = profile
            credential.save()
            _audit(request, 'add_credential', obj=credential, success=True, description='Credential added successfully')
            return redirect('repository:dashboard')
    else:
        form = CredentialForm()

    return render(request, 'repository/asset_form.html', {
        'form': form,
        'title': 'Add Credential',
        'subtitle': 'Upload certificates, awards, and other credential records.',
        'submit_label': 'Save Credential',
        'cancel_url': 'repository:dashboard',
    })


@login_required
def edit_credential(request, pk):
    credential = get_object_or_404(Credential, pk=pk)
    if not _can_manage(request.user, credential.owner):
        _audit(request, 'edit_credential', obj=credential, success=False, description='Permission denied for edit')
        raise PermissionDenied('You do not have permission to edit this record.')

    if request.method == 'POST':
        form = CredentialForm(request.POST, request.FILES, instance=credential)
        if form.is_valid():
            form.save()
            _audit(request, 'edit_credential', obj=credential, success=True, description='Credential edited successfully')
            return redirect('repository:dashboard')
    else:
        form = CredentialForm(instance=credential)

    return render(request, 'repository/asset_form.html', {
        'form': form,
        'title': 'Edit Credential',
        'subtitle': 'Update credential metadata or replace the uploaded file.',
        'submit_label': 'Save Changes',
        'cancel_url': 'repository:dashboard',
    })


@login_required
def delete_credential(request, pk):
    credential = get_object_or_404(Credential, pk=pk)
    if not _can_manage(request.user, credential.owner):
        _audit(request, 'delete_credential', obj=credential, success=False, description='Permission denied for delete')
        raise PermissionDenied('You do not have permission to delete this record.')

    if request.method == 'POST':
        credential.delete()
        _audit(request, 'delete_credential', obj=credential, success=True, description='Credential deleted successfully')
        return redirect('repository:dashboard')

    return render(request, 'repository/asset_confirm_delete.html', {
        'asset': credential,
        'asset_label': 'credential',
        'cancel_url': 'repository:dashboard',
    })


def download_credential(request, pk):
    credential = get_object_or_404(Credential, pk=pk)
    return _download_file(request.user, credential, 'credential_file', 'credential', request=request)


@login_required
def audit_trail(request):
    if not request.user.is_superuser:
        raise PermissionDenied('Admin access required to view the audit trail.')

    audit_entries = AuditEntry.objects.select_related('user').order_by('-timestamp')[:200]
    return render(request, 'repository/audit_trail.html', {
        'audit_entries': audit_entries,
    })


@login_required
def profile_settings(request):
    profile = _get_profile(request.user)

    if request.method == 'POST':
        form = ProfileSettingsForm(request.POST, is_staff=request.user.is_staff)
        if form.is_valid():
            request.user.email = form.cleaned_data.get('email', request.user.email)
            request.user.first_name = form.cleaned_data.get('first_name', request.user.first_name)
            request.user.last_name = form.cleaned_data.get('last_name', request.user.last_name)
            request.user.save(update_fields=['email', 'first_name', 'last_name'])

            profile.department = form.cleaned_data['department']
            if request.user.is_staff:
                profile.is_reviewer = form.cleaned_data['is_reviewer']
            profile.save()
            return redirect('repository:dashboard')
    else:
        form = ProfileSettingsForm(
            initial={
                'username': request.user.username,
                'email': request.user.email,
                'first_name': request.user.first_name,
                'last_name': request.user.last_name,
                'department': profile.department,
                'is_reviewer': profile.is_reviewer,
            },
            is_staff=request.user.is_staff,
        )

    return render(request, 'repository/profile_settings.html', {
        'form': form,
        'profile': profile,
        'is_staff': request.user.is_staff,
    })


def api_docs(request):
    endpoints = [
        {'method': 'POST', 'path': '/api/token/', 'description': 'Obtain a JWT access/refresh token pair.'},
        {'method': 'POST', 'path': '/api/token/refresh/', 'description': 'Refresh an access token.'},
        {'method': 'GET', 'path': '/api/papers/', 'description': 'List papers visible to the current user.'},
        {'method': 'GET', 'path': '/api/papers/mine/', 'description': 'List the current user\'s own papers.'},
        {'method': 'GET', 'path': '/api/papers/all-papers/', 'description': 'Reviewer-only view of all papers.'},
        {'method': 'POST', 'path': '/api/papers/bulk_create/', 'description': 'Create multiple papers in one request.'},
        {'method': 'PATCH', 'path': '/api/papers/bulk_update/', 'description': 'Reviewer-only bulk update of existing papers.'},
        {'method': 'GET', 'path': '/profile/', 'description': 'Update the current account profile settings.'},
        {'method': 'GET', 'path': '/datasets/add/', 'description': 'Create a new dataset record and upload a file.'},
        {'method': 'GET', 'path': '/credentials/add/', 'description': 'Create a new credential record and upload a file.'},
    ]

    return render(request, 'repository/api_docs.html', {
        'endpoints': endpoints,
    })