# New File: event_bus.py
import threading
from collections import defaultdict
from typing import Callable, Any

class MessageBus:
    """
    Central Message Broker to decouple components.
    Modules publish events, and modules subscribe to relevant events.
    """
    def __init__(self):
        self._subscribers = defaultdict(list)
        self._lock = threading.Lock()

    def subscribe(self, event_type: str, callback: Callable):
        """Register a callback function to be called when event_type is published."""
        with self._lock:
            self._subscribers[event_type].append(callback)
        print(f"[Bus] Subscriber registered for: {event_type}")

    def publish(self, event_type: str, data: Any = None):
        """Publish an event, triggering all subscribed callbacks."""
        print(f"\n[BUS] --- Publishing Event: {event_type} ---")
        with self._lock:
            callbacks = self._subscribers.get(event_type, [])
            for callback in callbacks:
                # Run callbacks in a new thread/task to prevent one slow callback
                # from blocking the main event loop.
                threading.Thread(target=callback, args=(data,), daemon=True).start()
    
# Initialize the global bus instance
event_bus = MessageBus()
