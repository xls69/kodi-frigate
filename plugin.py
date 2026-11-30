#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Kodi video plugin for configured go2rtc RTSP streams."""

import sys
import xbmc
import xbmcgui
import xbmcplugin
import xbmcaddon

if sys.version_info[0] >= 3:
    from urllib.parse import parse_qsl, urlencode
    from xbmcvfs import translatePath
else:
    from urlparse import parse_qsl
    from urllib import urlencode
    from xbmc import translatePath

addon = xbmcaddon.Addon()
addon_path = translatePath(addon.getAddonInfo('path'))
if isinstance(addon_path, bytes):
    addon_path = addon_path.decode('utf-8')
sys.path.insert(0, addon_path)

from stream_config import get_camera_streams

handle = int(sys.argv[1])


def build_url(query):
    return sys.argv[0] + '?' + urlencode(query)


def list_cameras():
    xbmcplugin.setContent(handle, 'videos')
    streams = get_camera_streams(addon)
    if not streams:
        xbmcgui.Dialog().notification(
            'Frigate NVR',
            'Configure the RTSP host and camera stream mapping in add-on settings.',
            xbmcgui.NOTIFICATION_WARNING, 5000
        )
        xbmcplugin.endOfDirectory(handle, succeeded=False)
        return

    for camera_name in sorted(streams):
        item = xbmcgui.ListItem(label=camera_name)
        item.setInfo('video', {'title': camera_name, 'mediatype': 'video'})
        item.setProperty('IsPlayable', 'true')
        item.addContextMenuItems([
            ('Open live preview overlay',
             'RunScript({},camera={})'.format(addon.getAddonInfo('id'), camera_name))
        ])
        xbmcplugin.addDirectoryItem(
            handle, build_url({'action': 'play', 'camera': camera_name}),
            item, isFolder=False
        )
    xbmcplugin.endOfDirectory(handle, succeeded=True)


def play_camera(camera_name):
    stream_url = get_camera_streams(addon).get(camera_name or '')
    if not stream_url:
        xbmc.log('[Frigate Plugin] No RTSP mapping for camera: {}'.format(camera_name), xbmc.LOGWARNING)
        xbmcgui.Dialog().notification(
            'Frigate NVR', 'No RTSP mapping for camera {}'.format(camera_name or ''),
            xbmcgui.NOTIFICATION_WARNING, 4000
        )
        xbmcplugin.setResolvedUrl(handle, False, xbmcgui.ListItem())
        return

    xbmc.log('[Frigate Plugin] Playing configured RTSP camera: {}'.format(camera_name), xbmc.LOGINFO)
    item = xbmcgui.ListItem(path=stream_url)
    item.setInfo('video', {'title': camera_name})
    item.setProperty('IsPlayable', 'true')
    item.setProperty('IsInternetStream', 'true')
    xbmcplugin.setResolvedUrl(handle, True, item)


def router(query):
    params = dict(parse_qsl(query)) if query else {}
    if params.get('action') == 'play':
        play_camera(params.get('camera'))
    else:
        list_cameras()


if __name__ == '__main__':
    query = sys.argv[2][1:] if len(sys.argv) > 2 and sys.argv[2].startswith('?') else ''
    router(query)
