from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsOperatorOrAdminOrReadOnly(BasePermission):
    """Authenticated users can read; operators and admins can modify."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.can_edit_config


class IsOperatorOrAdmin(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.can_edit_config


class IsApproverOrAdmin(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.can_approve_cc


class IsAdminRole(BasePermission):
    """Restricted to users holding the admin role (or superusers)."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.is_admin
