from django.urls import re_path

from . import consumers

websocket_urlpatterns = [
    re_path(r"^ws/tasks/$", consumers.TaskEventsConsumer.as_asgi()),
    re_path(r"^ws/tasks/(?P<task_id>\d+)/$", consumers.TaskEventsConsumer.as_asgi()),
    re_path(
        r"^ws/change-controls/(?P<cc_id>\d+)/$",
        consumers.ChangeControlEventsConsumer.as_asgi(),
    ),
]
