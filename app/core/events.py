import asyncio
from typing import Dict, Set

class OrderEventManager:
    def __init__(self):
       
        self._listeners: Dict[int, Set[asyncio.Queue]] = {}

    def subscribe(self, order_id: int) -> asyncio.Queue:
        """Registers a new queue for a specific order stream."""
        queue = asyncio.Queue()
        if order_id not in self._listeners:
            self._listeners[order_id] = set()
        self._listeners[order_id].add(queue)
        return queue

    def unsubscribe(self, order_id: int, queue: asyncio.Queue):
        """Removes a queue when a client disconnects."""
        if order_id in self._listeners:
            self._listeners[order_id].discard(queue)
            if not self._listeners[order_id]:
                del self._listeners[order_id]

    async def notify(self, order_id: int, status: str):
        """Pushes a status update to all connected listeners for an order."""
        if order_id in self._listeners:
            for queue in self._listeners[order_id]: 
                await queue.put(status)

# Create a single global instance we can import anywhere
order_event_manager = OrderEventManager()