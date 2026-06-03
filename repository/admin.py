from django.contrib import admin
from .models import AuditEntry, FacultyProfile, ResearchPaper, CoAuthor, Dataset, Credential

class CoAuthorInline(admin.TabularInline):
    """
    Enables adding multiple co-authors dynamically inline 
    on the research paper creation page.
    """
    model = CoAuthor
    extra = 1 


@admin.register(FacultyProfile)
class FacultyProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'department', 'is_reviewer']
    list_select_related = ['user']
    search_fields = ['user__username', 'department']
    list_filter = ['is_reviewer', 'department']

@admin.register(ResearchPaper)
class ResearchPaperAdmin(admin.ModelAdmin):
    list_display = ['title', 'owner', 'created_at']
    list_select_related = ['owner', 'owner__user']
    search_fields = ['title', 'owner__user__username', 'abstract']
    list_filter = ['created_at', 'owner__department']
    inlines = [CoAuthorInline]

@admin.register(Dataset)
class DatasetAdmin(admin.ModelAdmin):
    list_display = ['title', 'owner']
    list_select_related = ['owner', 'owner__user']
    search_fields = ['title', 'owner__user__username']


@admin.register(Credential)
class CredentialAdmin(admin.ModelAdmin):
    list_display = ['title', 'issuer', 'owner', 'issued_at']
    list_select_related = ['owner', 'owner__user']
    search_fields = ['title', 'issuer', 'owner__user__username']


@admin.register(AuditEntry)
class AuditEntryAdmin(admin.ModelAdmin):
    list_display = ['timestamp', 'user', 'action', 'object_type', 'object_id', 'success', 'ip_address']
    list_filter = ['action', 'success', 'timestamp']
    search_fields = ['user__username', 'description', 'object_type']
    readonly_fields = ['timestamp', 'user', 'action', 'object_type', 'object_id', 'success', 'ip_address', 'description', 'metadata']

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(CoAuthor)
class CoAuthorAdmin(admin.ModelAdmin):
    list_display = ['name', 'institution', 'paper']
    list_select_related = ['paper']