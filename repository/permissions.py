from rest_framework import permissions


class OwnerOrManagerMixin:
    def get_profile(self, user):
        return getattr(user, 'facultyprofile', None)

    def can_manage_object(self, user, obj):
        profile = self.get_profile(user)
        if not profile:
            return False

        return user.is_staff or obj.owner == profile


class IsOwnerOrManager(OwnerOrManagerMixin, permissions.BasePermission):

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True

        return self.can_manage_object(request.user, obj)


class IsOwnerOrReadOnly(IsOwnerOrManager):
    pass