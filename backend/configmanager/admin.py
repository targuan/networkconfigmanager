from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    ChangeControl,
    ChangeControlEvent,
    Configlet,
    ConfigletRevision,
    Device,
    Role,
    Task,
    User,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (("NCM Roles", {"fields": ("roles",)}),)
    list_display = ("username", "email", "role_display", "is_staff", "is_active")


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name",)


@admin.register(Configlet)
class ConfigletAdmin(admin.ModelAdmin):
    list_display = ("name", "platform", "version", "updated_at")
    search_fields = ("name", "description")


@admin.register(ConfigletRevision)
class ConfigletRevisionAdmin(admin.ModelAdmin):
    list_display = ("configlet", "version", "author", "created_at")


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("hostname", "management_ip", "platform", "connection_mode", "configlet", "status")
    list_filter = ("platform", "connection_mode", "status")
    search_fields = ("hostname", "management_ip", "site")


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("id", "device", "configlet_name", "action", "status", "change_control", "created_at")
    list_filter = ("status", "action")


@admin.register(ChangeControl)
class ChangeControlAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "status", "created_by", "reviewed_by", "executed_at")
    list_filter = ("status",)


@admin.register(ChangeControlEvent)
class ChangeControlEventAdmin(admin.ModelAdmin):
    list_display = ("change_control", "event_type", "actor", "created_at")
