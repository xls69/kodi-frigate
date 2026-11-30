# -*- coding: utf-8 -*-
"""
Frigate NVR Integration Service
Background service that listens for Frigate detection events via MQTT
and opens the mapped RTSP camera preview.
"""

import sys
import os
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

addon = xbmcaddon.Addon()
addon_path = xbmcvfs.translatePath(addon.getAddonInfo('path'))
if isinstance(addon_path, bytes):
    addon_path = addon_path.decode('utf-8')
sys.path.insert(0, addon_path)

from stream_config import get_camera_streams
from mqtt_listener import FrigateMQTTListener


class FrigateService:
    """Main service coordinating MQTT events and local RTSP streams."""

    MQTT_RETRY_SECONDS = 30

    def __init__(self):
        self.addon = xbmcaddon.Addon()
        self.monitor = xbmc.Monitor()
        self.mqtt_listener = None
        self.camera_streams = {}
        self.running = False
        self.mqtt_retry_at = 0

        xbmc.log('[Frigate] Service initialized', xbmc.LOGINFO)

    def load_settings(self, log_settings=False):
        settings = {
            'rtsp_host': self.addon.getSetting('rtsp_host'),
            'rtsp_port': self.addon.getSetting('rtsp_port') or '8554',
            'rtsp_username': self.addon.getSetting('rtsp_username'),
            'rtsp_password': self.addon.getSetting('rtsp_password'),
            'camera_streams': self.addon.getSetting('camera_streams'),
            'mqtt_host': (self.addon.getSetting('mqtt_host') or '').strip(),
            'mqtt_port': int(self.addon.getSetting('mqtt_port') or '1883'),
            'mqtt_username': self.addon.getSetting('mqtt_username'),
            'mqtt_password': self.addon.getSetting('mqtt_password'),
            'mqtt_topic_prefix': self.addon.getSetting('mqtt_topic_prefix') or 'frigate',
            'trigger_objects': self.addon.getSetting('trigger_objects') or 'person,car,dog,cat',
            'min_confidence': int(self.addon.getSetting('min_confidence') or '70'),
            'trigger_on_new_only': self.addon.getSetting('trigger_on_new_only') == 'true',
            'trigger_cameras': self.addon.getSetting('trigger_cameras') or '',
        }
        if log_settings:
            self._log_settings(settings)
        return settings

    def _log_settings(self, settings):
        xbmc.log(
            '[Frigate] Settings: RTSP host={0}:{1}, MQTT host={2}:{3}'.format(
                settings['rtsp_host'], settings['rtsp_port'],
                settings['mqtt_host'], settings['mqtt_port']
            ),
            xbmc.LOGINFO
        )

    def initialize_mqtt_listener(self, settings):
        """Create a listener; retain it only after its initial connection succeeds."""
        mqtt_host = settings['mqtt_host']
        if not mqtt_host:
            xbmc.log('[Frigate] MQTT host is empty; detection events are disabled', xbmc.LOGWARNING)
            self.mqtt_listener = None
            return False

        listener = FrigateMQTTListener(
            mqtt_host,
            settings['mqtt_port'],
            settings['mqtt_username'] or None,
            settings['mqtt_password'] or None,
            settings['mqtt_topic_prefix']
        )
        listener.set_event_callback(self.on_detection_event)

        trigger_objects = [
            item.strip() for item in settings['trigger_objects'].split(',') if item.strip()
        ]
        trigger_cameras = [
            item.strip() for item in settings['trigger_cameras'].split(',') if item.strip()
        ]
        listener.set_filters(
            trigger_objects,
            settings['min_confidence'],
            settings['trigger_on_new_only'],
            trigger_cameras
        )

        if listener.start():
            self.mqtt_listener = listener
            xbmc.log('[Frigate] MQTT listener started successfully', xbmc.LOGINFO)
            return True

        # start() failed before the Paho network loop was running. Drop the
        # failed instance so the service can create a fresh client on retry.
        self.mqtt_listener = None
        xbmc.log(
            '[Frigate] MQTT initial connection failed; will retry in {} seconds'.format(
                self.MQTT_RETRY_SECONDS
            ),
            xbmc.LOGWARNING
        )
        return False

    def on_detection_event(self, camera_name, object_type, event_data):
        xbmc.log(
            '[Frigate] Detection event: camera={0}, object={1}'.format(
                camera_name, object_type
            ),
            xbmc.LOGINFO
        )

        # Frigate camera names in MQTT must match the left side of the local RTSP map.
        if camera_name not in self.camera_streams:
            xbmc.log(
                '[Frigate] No RTSP mapping for camera: {0}'.format(camera_name),
                xbmc.LOGWARNING
            )
            xbmcgui.Dialog().notification(
                'Frigate',
                '{0} detected on {1} (no RTSP mapping)'.format(
                    object_type.title(), camera_name
                ),
                xbmcgui.NOTIFICATION_INFO,
                5000
            )
            return

        self.display_camera(camera_name)

    def display_camera(self, camera_name):
        try:
            addon_id = self.addon.getAddonInfo('id')
            command = 'RunScript({0},camera={1})'.format(addon_id, camera_name)
            xbmc.log('[Frigate] Executing display command: {0}'.format(command), xbmc.LOGINFO)
            xbmc.executebuiltin(command)
        except Exception as error:
            xbmc.log('[Frigate] Error displaying camera: {0}'.format(error), xbmc.LOGERROR)

    def start(self):
        xbmc.log('[Frigate] Starting Frigate MQTT + RTSP service', xbmc.LOGINFO)
        settings = self.load_settings(log_settings=True)

        self.camera_streams = get_camera_streams(self.addon)
        xbmc.log(
            '[Frigate] Loaded {0} local RTSP camera mappings'.format(
                len(self.camera_streams)
            ),
            xbmc.LOGINFO
        )

        if settings['mqtt_host']:
            if not self.initialize_mqtt_listener(settings):
                self.mqtt_retry_at = time.time() + self.MQTT_RETRY_SECONDS
        else:
            self.mqtt_retry_at = 0

        self.running = True
        self.last_settings = settings

        if self.mqtt_listener:
            xbmc.log(
                '[Frigate] Service running with MQTT enabled; waiting for detection events',
                xbmc.LOGINFO
            )
        else:
            xbmc.log(
                '[Frigate] Service running without MQTT; camera plugin remains available',
                xbmc.LOGWARNING
            )

        while not self.monitor.abortRequested():
            for _ in range(10):
                if self.monitor.waitForAbort(1):
                    break
            if self.monitor.abortRequested():
                break

            current_settings = self.load_settings()
            settings_changed = self._settings_changed(self.last_settings, current_settings)

            if settings_changed:
                xbmc.log('[Frigate] Settings changed; applying updates', xbmc.LOGINFO)
                mqtt_connection_changed = self._mqtt_connection_changed(
                    self.last_settings, current_settings
                )
                filter_settings_changed = self._filter_settings_changed(
                    self.last_settings, current_settings
                )
                rtsp_settings_changed = self._rtsp_settings_changed(
                    self.last_settings, current_settings
                )

                if rtsp_settings_changed:
                    self.camera_streams = get_camera_streams(self.addon)
                    xbmc.log('[Frigate] Reloaded local RTSP camera mappings', xbmc.LOGINFO)

                if mqtt_connection_changed:
                    if self.mqtt_listener:
                        self.mqtt_listener.stop()
                        self.mqtt_listener = None

                    if current_settings['mqtt_host']:
                        if self.initialize_mqtt_listener(current_settings):
                            self.mqtt_retry_at = 0
                        else:
                            self.mqtt_retry_at = time.time() + self.MQTT_RETRY_SECONDS
                    else:
                        self.mqtt_retry_at = 0
                elif filter_settings_changed and self.mqtt_listener:
                    trigger_objects = [
                        item.strip() for item in current_settings['trigger_objects'].split(',')
                        if item.strip()
                    ]
                    trigger_cameras = [
                        item.strip() for item in current_settings['trigger_cameras'].split(',')
                        if item.strip()
                    ]
                    self.mqtt_listener.set_filters(
                        trigger_objects,
                        current_settings['min_confidence'],
                        current_settings['trigger_on_new_only'],
                        trigger_cameras
                    )

                self._log_settings(current_settings)
                self.last_settings = current_settings

            # If the first connection failed, or a settings change caused a
            # failed connection, retry with a fresh Paho client periodically.
            # For an established connection, Paho's loop_start handles reconnects.
            if (
                not self.mqtt_listener
                and current_settings['mqtt_host']
                and time.time() >= self.mqtt_retry_at
            ):
                xbmc.log('[Frigate] Retrying MQTT connection...', xbmc.LOGINFO)
                if self.initialize_mqtt_listener(current_settings):
                    self.mqtt_retry_at = 0
                else:
                    self.mqtt_retry_at = time.time() + self.MQTT_RETRY_SECONDS

        self.stop()

    def _settings_changed(self, old_settings, new_settings):
        return (
            self._mqtt_connection_changed(old_settings, new_settings)
            or self._filter_settings_changed(old_settings, new_settings)
            or self._rtsp_settings_changed(old_settings, new_settings)
        )

    def _mqtt_connection_changed(self, old_settings, new_settings):
        keys = [
            'mqtt_host', 'mqtt_port', 'mqtt_username',
            'mqtt_password', 'mqtt_topic_prefix'
        ]
        return any(old_settings.get(key) != new_settings.get(key) for key in keys)

    def _filter_settings_changed(self, old_settings, new_settings):
        keys = [
            'trigger_objects', 'min_confidence',
            'trigger_on_new_only', 'trigger_cameras'
        ]
        return any(old_settings.get(key) != new_settings.get(key) for key in keys)

    def _rtsp_settings_changed(self, old_settings, new_settings):
        keys = [
            'rtsp_host', 'rtsp_port', 'rtsp_username',
            'rtsp_password', 'camera_streams'
        ]
        return any(old_settings.get(key) != new_settings.get(key) for key in keys)

    def stop(self):
        xbmc.log('[Frigate] Stopping Frigate MQTT + RTSP service', xbmc.LOGINFO)
        if self.mqtt_listener:
            self.mqtt_listener.stop()
            self.mqtt_listener = None
        self.running = False


if __name__ == '__main__':
    FrigateService().start()
