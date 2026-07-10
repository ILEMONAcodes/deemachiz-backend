import asyncio
from typing import Dict, Set

class NotificationManager:
    def __init__(self):
        # Maps user_id to a set of active asyncio queues
        self.active_connections: Dict[int, Set[asyncio.Queue]] = {}

    async def subscribe(self, user_id: int) -> asyncio.Queue:
        """Registers a mobile client's streaming channel."""
        queue = asyncio.Queue()
        if user_id not in self.active_connections:
            self.active_connections[user_id] = set()
        self.active_connections[user_id].add(queue)
        return queue

    async def unsubscribe(self, user_id: int, queue: asyncio.Queue):
        """Cleans up connection allocations when a client disconnects."""
        if user_id in self.active_connections:
            self.active_connections[user_id].discard(queue)
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]

    async def broadcast_to_user(self, user_id: int, data: dict):
        """Pushes real-time database updates down to the matching user."""
        if user_id in self.active_connections:
            for queue in self.active_connections[user_id]:
                await queue.put(data)

# Instantiate a global singleton worker instance
notification_manager = NotificationManager()