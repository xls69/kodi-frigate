# -*- coding: utf-8 -*-
"""Locate the FFmpeg command-line executable on Kodi/CoreELEC systems."""

import os
import platform

import xbmcaddon
import xbmcvfs


def find_ffmpeg():
    """Return an executable FFmpeg path, or None when it is not installed."""
    binary = 'ffmpeg.exe' if platform.system() == 'Windows' else 'ffmpeg'
    candidates = []

    # Prefer an executable already available through PATH.
    for directory in os.environ.get('PATH', '').split(os.pathsep):
        if directory:
            candidates.append(os.path.join(directory, binary))

    # CoreELEC/LibreELEC ships FFmpeg Tools as a Kodi program add-on.
    try:
        ffmpeg_addon = xbmcaddon.Addon('tools.ffmpeg-tools')
        addon_path = xbmcvfs.translatePath(ffmpeg_addon.getAddonInfo('path'))
        if isinstance(addon_path, bytes):
            addon_path = addon_path.decode('utf-8')
        candidates.append(os.path.join(addon_path, 'bin', binary))
    except Exception:
        # The program add-on is optional and may not be installed.
        pass

    # Standard CoreELEC location, useful even if Addon() lookup is unavailable.
    if platform.system() != 'Windows':
        candidates.append('/storage/.kodi/addons/tools.ffmpeg-tools/bin/ffmpeg')

    seen = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate

    return None
