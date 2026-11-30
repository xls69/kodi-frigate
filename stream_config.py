# -*- coding: utf-8 -*-
"""Build authenticated go2rtc RTSP URLs from Kodi add-on settings."""

from urllib.parse import quote


def get_camera_streams(addon):
    """Return {Frigate camera name: RTSP URL} from the local mapping setting."""
    host = (addon.getSetting('rtsp_host') or '').strip()
    if not host:
        return {}

    if host.startswith('[') and host.endswith(']'):
        host = host[1:-1]
    if ':' in host:
        host = '[{}]'.format(host)

    port_text = (addon.getSetting('rtsp_port') or '8554').strip()
    try:
        port = int(port_text)
        if not 1 <= port <= 65535:
            raise ValueError('port out of range')
    except (TypeError, ValueError):
        port = 8554

    username = (addon.getSetting('rtsp_username') or '').strip()
    password = addon.getSetting('rtsp_password') or ''
    auth = ''
    if username or password:
        auth = quote(username, safe='')
        if password:
            auth += ':' + quote(password, safe='')
        auth += '@'

    raw_mapping = (addon.getSetting('camera_streams') or '').strip()
    streams = {}
    for entry in raw_mapping.split(','):
        entry = entry.strip()
        if not entry:
            continue
        if '=' in entry:
            camera_name, stream_name = entry.split('=', 1)
        else:
            camera_name = stream_name = entry

        camera_name = camera_name.strip()
        stream_name = stream_name.strip().lstrip('/')
        if camera_name and stream_name:
            streams[camera_name] = 'rtsp://{}{}:{}/{}'.format(
                auth, host, port, quote(stream_name, safe='/')
            )
    return streams
