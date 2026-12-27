from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .metrics import WS_CONNECTIONS, WS_MESSAGES


class TaskEventsConsumer(AsyncJsonWebsocketConsumer):
    """Stream real-time task status updates and execution logs."""

    consumer_name = "tasks"

    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        task_id = self.scope["url_route"]["kwargs"].get("task_id")
        self.group_name = f"task_{task_id}" if task_id is not None else "tasks_all"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        WS_CONNECTIONS.labels(consumer=self.consumer_name).inc()

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
            WS_CONNECTIONS.labels(consumer=self.consumer_name).dec()

    async def task_event(self, event):
        WS_MESSAGES.labels(consumer=self.consumer_name, event_type=event["payload"].get("type", "unknown")).inc()
        await self.send_json(event["payload"])


class ChangeControlEventsConsumer(AsyncJsonWebsocketConsumer):
    """Stream real-time Change Control status updates and associated task logs/status."""

    consumer_name = "change_control"

    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        cc_id = self.scope["url_route"]["kwargs"]["cc_id"]
        self.group_name = f"cc_{cc_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        WS_CONNECTIONS.labels(consumer=self.consumer_name).inc()

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)
            WS_CONNECTIONS.labels(consumer=self.consumer_name).dec()

    async def task_event(self, event):
        WS_MESSAGES.labels(consumer=self.consumer_name, event_type=event["payload"].get("type", "unknown")).inc()
        await self.send_json(event["payload"])

    async def cc_event(self, event):
        WS_MESSAGES.labels(consumer=self.consumer_name, event_type=event["payload"].get("type", "unknown")).inc()
        await self.send_json(event["payload"])
