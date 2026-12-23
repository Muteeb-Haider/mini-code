"""Publish and subscribe between parts of the shop."""


class EventBus:
    def __init__(self) -> None:
        self.handlers: dict[str, list] = {}

    def subscribe(self, event: str, handler) -> None:
        self.handlers.setdefault(event, []).append(handler)

    def publish(self, event: str, payload) -> int:
        """Call every handler for the event. Returns how many were called."""
        handlers = list(self.handlers.get(event, []))
        for handler in handlers:
            handler(payload)
        return len(handlers)
