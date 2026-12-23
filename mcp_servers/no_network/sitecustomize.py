"""Python imports this at startup when its folder is on PYTHONPATH. It makes outgoing socket connections fail."""
import socket


def _blocked(*args, **kwargs):
    raise OSError("network access is blocked by mini-code")


socket.socket.connect = socket.socket.connect_ex = socket.getaddrinfo = _blocked
