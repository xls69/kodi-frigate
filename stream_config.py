# -*- coding: utf-8 -*-
"""
Build RTSP URLs from Kodi addon settings.

Camera mapping syntax:
    frigate_camera_name=go2rtc_stream_name,another_camera=another_stream
"""

from urllib.parse import quote


def get_camera_streams(addon):
    """Return {Frigate camera name: authenticated go2rtc RTSP URL}."""
    host = (addon.getSetting('rtsp_host') or '').strip()
    if not host:
        return {}

    port_text = (addon.getSetting('rtsp_port') or '8554').strip()
    try:
        port = int(port_text)
        if port < 1 or port > 65535:
            raise ValueError('port out of range')
    except (TypeError, ValueError):
        port = 8554

    username = (addon.getSetting('rtsp_username') or '').strip()
    password = addon.getSetting('rtsp_password') or ''

    # Bracket IPv6 literals when constructing the authority.
    if ':' in host and not (host.startswith('[') and host.endswith(']')):
        host = '[{}]'.format(host)

    auth = ''
    if username or password:
        auth = '{}:{}@'.format(quote(username, safe=''), quote(password, safe=''))

    raw_mapping = (addon.getSetting('camera_streams') or '').strip()
    streams = {}

    for entry in raw_mapping.split(','):
        entry = entry.strip()
        if not entry:
            continue

        if '=' in entry:
            camera_name, stream_name = entry.split('=', 1)
        else:
            # Allow shorthand "camera" when the go2rtc stream has the same name.
            camera_name = stream_name = entry

        camera_name = camera_name.strip()
        stream_name = stream_name.strip().lstrip('/')

        if not camera_name or not stream_name:
            continue

        streams[camera_name] = 'rtsp://{}{}:{}/{}'.format(
            auth, host, port, quote(stream_name, safe='/')
        )

    return streams
