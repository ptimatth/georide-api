"""Regression tests for GeoRide Socket.IO client lifecycle."""
import importlib
import sys
import types
from unittest.mock import Mock


def load_socket_module(monkeypatch):
    """Load the socket module with an isolated Socket.IO client fake."""
    class FakeSocketIOClient:
        def __init__(self, **kwargs):
            self.options = kwargs
            self.handlers = {}
            self.connected = False

        def on(self, event, handler=None):
            if handler is not None:
                self.handlers[event] = handler
                return handler

            def register(callback):
                self.handlers[event] = callback
                return callback
            return register

    socketio = types.ModuleType("socketio")
    setattr(socketio, "Client", FakeSocketIOClient)
    monkeypatch.setitem(sys.modules, "socketio", socketio)

    import georideapilib.socket as socket_module
    return importlib.reload(socket_module)


def test_socket_instances_keep_event_handlers_isolated(monkeypatch):
    socket_module = load_socket_module(monkeypatch)
    first = socket_module.GeoRideSocket()
    second = socket_module.GeoRideSocket()
    first_position = Mock()
    second_position = Mock()
    first.subscribe_position(first_position)
    second.subscribe_position(second_position)

    first.init()
    second.init()

    first._sio.handlers["position"]({"trackerId": "first"})
    second._sio.handlers["position"]({"trackerId": "second"})

    first_position.assert_called_once_with({"trackerId": "first"})
    second_position.assert_called_once_with({"trackerId": "second"})
    assert first._sio is not second._sio


def test_socket_reconnects_without_a_finite_attempt_limit(monkeypatch):
    socket_module = load_socket_module(monkeypatch)
    client = socket_module.GeoRideSocket()._sio

    assert client.options["reconnection"] is True
    assert client.options["reconnection_attempts"] == 0
