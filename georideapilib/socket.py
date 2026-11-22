"""GeoRide Socket.IO client with per-instance handlers and resilient reconnects."""
import logging
import threading

import socketio

from georideapilib.api import GEORIDE_SOCKET_HOST

_LOGGER = logging.getLogger(__name__)


class GeoRideSocket:
    """Manage one independent GeoRide Socket.IO connection."""

    _RECONNECT_DELAY_BASE = 5
    _RECONNECT_DELAY_MAX = 300

    def __init__(self):
        self._on_message_callback = None
        self._on_device_callback = None
        self._on_position_callback = None
        self._on_alarm_callback = None
        self._on_refresh_tracker_callback = None
        self._on_locked_callback = None
        self._initialised = False
        self._stop_event = threading.Event()
        self._sio = socketio.Client(
            reconnection=True,
            reconnection_attempts=0,
            reconnection_delay=1,
            reconnection_delay_max=5,
            randomization_factor=0.5,
        )

    def subscribe_on_message(self, callback_function):
        """Subscribe to authentication information messages."""
        self._on_message_callback = callback_function

    def subscribe_device(self, callback_function):
        """Subscribe to device-added or device-updated events."""
        self._on_device_callback = callback_function

    def subscribe_position(self, callback_function):
        """Subscribe to tracker position events."""
        self._on_position_callback = callback_function

    def subscribe_alarm(self, callback_function):
        """Subscribe to tracker alarm events."""
        self._on_alarm_callback = callback_function

    def subscribe_refresh_tracker(self, callback_function):
        """Subscribe to tracker-list refresh instructions."""
        self._on_refresh_tracker_callback = callback_function

    def subscribe_locked(self, callback_function):
        """Subscribe to tracker lock-state events."""
        self._on_locked_callback = callback_function

    @property
    def is_connected(self):
        """Whether the underlying Socket.IO client is connected."""
        return self._sio.connected

    def init(self):
        """Register event handlers once for this client instance."""
        if self._initialised:
            return

        self._sio.on("connect", self._on_connect)
        self._sio.on("disconnect", self._on_disconnect)
        self._sio.on("message", self._on_message)
        self._sio.on("device", self._on_device)
        self._sio.on("position", self._on_position)
        self._sio.on("alarm", self._on_alarm)
        self._sio.on("refreshTrackersInstruction", self._on_refresh_tracker)
        self._sio.on("lockedPosition", self._on_locked)
        self._initialised = True

    def _on_connect(self):
        _LOGGER.info("GeoRide socket connected")

    def _on_disconnect(self):
        _LOGGER.info("GeoRide socket disconnected")

    def _dispatch(self, event_name, callback_function, data=None):
        _LOGGER.debug("GeoRide socket event %s: %s", event_name, data)
        if callback_function is not None:
            try:
                if data is None:
                    callback_function()
                else:
                    callback_function(data)
            except Exception:
                _LOGGER.exception("Error in GeoRide socket %s callback", event_name)

    def _on_message(self, data):
        self._dispatch("message", self._on_message_callback, data)

    def _on_device(self, data):
        self._dispatch("device", self._on_device_callback, data)

    def _on_position(self, data):
        self._dispatch("position", self._on_position_callback, data)

    def _on_alarm(self, data):
        self._dispatch("alarm", self._on_alarm_callback, data)

    def _on_refresh_tracker(self):
        self._dispatch("refreshTrackersInstruction", self._on_refresh_tracker_callback)

    def _on_locked(self, data):
        self._dispatch("lockedPosition", self._on_locked_callback, data)

    def connect(self, auth_token):
        """Connect and keep retrying initial failures until disconnected."""
        if not self._initialised:
            _LOGGER.error("Please call init() before connect()")
            return

        self._stop_event.clear()
        attempt = 0
        while not self._stop_event.is_set():
            try:
                self._sio.connect(GEORIDE_SOCKET_HOST, headers={"token": auth_token})
                # Socket.IO handles reconnects after an established session drops.
                # wait() returns when the client is intentionally disconnected.
                self._sio.wait()
                if self._stop_event.is_set():
                    break
                _LOGGER.warning("GeoRide socket stopped; reconnecting")
            except Exception:
                if self._stop_event.is_set():
                    break
                _LOGGER.exception("GeoRide socket connection failed")

            delay = min(
                self._RECONNECT_DELAY_BASE * (2 ** attempt),
                self._RECONNECT_DELAY_MAX,
            )
            attempt += 1
            _LOGGER.info("Retrying GeoRide socket connection in %s seconds", delay)
            self._stop_event.wait(delay)

    def disconnect(self):
        """Stop reconnecting and close this client's connection."""
        self._stop_event.set()
        if self._sio.connected:
            self._sio.disconnect()
