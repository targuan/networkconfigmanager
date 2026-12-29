from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

router = DefaultRouter()
router.register(r"users", views.UserViewSet, basename="user")
router.register(r"roles", views.RoleViewSet, basename="role")
router.register(r"configlets", views.ConfigletViewSet, basename="configlet")
router.register(r"devices", views.DeviceViewSet, basename="device")
router.register(r"tasks", views.TaskViewSet, basename="task")
router.register(r"change-controls", views.ChangeControlViewSet, basename="change-control")

urlpatterns = [
    path("health/", views.health_check, name="health-check"),
    path("auth/token/", views.CustomTokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("auth/me/", views.current_user, name="current-user"),
    path("dashboard/stats/", views.dashboard_stats, name="dashboard-stats"),
    path("search/", views.search_view, name="search"),
    path("jobs/<str:task_id>/", views.job_status, name="job-status"),
    path("devices/bulk-apply-intended/", views.bulk_apply_intended_view, name="devices-bulk-apply-intended"),
    path("", include(router.urls)),
]
