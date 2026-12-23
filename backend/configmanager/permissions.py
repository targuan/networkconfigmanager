from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import User


class IsOperatorOrAdminOrReadOnly(BasePermission):
    """Authenticated users can read; operators and admins can modify."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in (User.Role.OPERATOR, User.Role.ADMIN) or request.user.is_superuser


class IsOperatorOrAdmin(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.role in (User.Role.OPERATOR, User.Role.ADMIN) or request.user.is_superuser


class IsApproverOrAdmin(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.role in (User.Role.APPROVER, User.Role.ADMIN) or request.user.is_superuser


class IsAdminRole(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.role == User.Role.ADMIN or request.user.is_superuser
