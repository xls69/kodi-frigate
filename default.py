#!/usr/bin/python
# -*- coding: utf-8 -*-
"""Animated RTSP preview over current Kodi playback, without replacing it.

FFmpeg reads the go2rtc RTSP restream and writes a rolling sequence of JPEG
frames. Kodi refreshes the existing image overlay from those frames.
"""

import os
import sys
import time
import random
import string
import subprocess
import platform
from threading import Thread

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

if sys.version_info[0] >= 3:
    INFO = xbmc.LOGINFO
    from xbmcvfs import translatePath
else:
    INFO = xbmc.LOGNOTICE
    from xbmc import translatePath

DEBUG = xbmc.LOGDEBUG
ACTION_PREVIOUS_MENU = 10
ACTION_STOP = 13
ACTION_NAV_BACK = 92
ACTION_BACKSPACE = 110

__addon__ = xbmcaddon.Addon()
__addon_id__ = __addon__.getAddonInfo('id')
__addon_path__ = __addon__.getAddonInfo('path')
__profile__ = translatePath(__addon__.getAddonInfo('profile'))
__loading__ = os.path.join(__addon_path__, 'loading.gif')
if isinstance(__profile__, bytes):
    __profile__ = __profile__.decode('utf-8')
if not xbmcvfs.exists(__profile__):
    xbmcvfs.mkdirs(__profile__)

sys.path.insert(0, __addon_path__)
from stream_config import get_camera_streams
from ffmpeg_utils import find_ffmpeg


def _setting_int(name, default):
    try:
        return int(float(__addon__.getSetting(name) or str(default)))
    except (TypeError, ValueError):
        return default


SETTINGS = {
    'width': max(64, _setting_int('width', 640)),
    'height': max(64, _setting_int('height', 480)),
    'interval': max(50, _setting_int('interval', 100)),
    'autoClose': __addon__.getSetting('autoClose') != 'false',
    'duration': max(1, _setting_int('duration', 15)) * 1000,
    'padding': max(0, _setting_int('padding', 20)),
    'animate': __addon__.getSetting('animate') != 'false',
    'aspectRatio': _setting_int('aspectRatio', 2)
}
ffmpeg_exec = 'ffmpeg.exe' if platform.system() == 'Windows' else 'ffmpeg'


def log(message, loglevel=INFO):
    xbmc.log('[{}] {}'.format(__addon_id__, message), loglevel)


def which(program):
    for path in os.environ.get('PATH', '').split(os.path.pathsep):
        candidate = os.path.join(path, program)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


camera_name = None
for argument in sys.argv[1:]:
    if '=' not in argument:
        continue
    key, value = argument.split('=', 1)
    if key == 'camera':
        camera_name = value
    elif key == 'duration':
        try:
            SETTINGS['duration'] = max(1, int(value))
        except ValueError:
            pass


class CamPreviewDialog(xbmcgui.WindowDialog):
    """RTSP-fed image overlay that leaves the current Kodi video playing."""

    def __init__(self, name, stream_url):
        super(CamPreviewDialog, self).__init__()
        self.camera_name = name
        self.stream_url = stream_url
        self.isRunning = False
        safe_name = ''.join(
            char if char.isalnum() or char in '._-' else '_'
            for char in name
        )
        self.lock_file = os.path.join(
            __profile__, 'overlay_active_{}.lock'.format(safe_name)
        )
        random_name = ''.join(
            random.choice(string.ascii_letters + string.digits)
            for _ in range(16)
        )
        self.tmpdir = os.path.join(__profile__, 'frigate_preview_' + random_name)
        xbmcvfs.mkdirs(self.tmpdir)
        self.frame_pattern = os.path.join(self.tmpdir, 'frame_%06d.jpg')
        self.frame_index = 1
        self.ffmpeg_process = None
        self.ffmpeg_log = None
        self.update_thread = None

        # Control coordinates are relative to this WindowDialog, so use its
        # dimensions rather than assuming they match the global screen size.
        screen_width = xbmcgui.getScreenWidth()
        screen_height = xbmcgui.getScreenHeight()
        window_width = self.getWidth() or screen_width
        window_height = self.getHeight() or screen_height
        padding_x = min(SETTINGS['padding'], max(0, (window_width - 1) // 2))
        padding_y = min(SETTINGS['padding'], max(0, (window_height - 1) // 2))
        available_width = max(1, window_width - 2 * padding_x)
        available_height = max(1, window_height - 2 * padding_y)
        width = min(SETTINGS['width'], available_width)
        height = min(SETTINGS['height'], available_height)
        x = padding_x + (available_width - width) // 2
        y = padding_y + (available_height - height) // 2
        log(
            'Preview layout: dialog={}x{}, screen={}x{}, control=({}, {}) {}x{}'.format(
                window_width, window_height, screen_width, screen_height,
                x, y, width, height
            ),
            DEBUG
        )
        self.control = xbmcgui.ControlImage(
            x, y, width, height, __loading__,
            aspectRatio=SETTINGS['aspectRatio']
        )
        self.addControl(self.control)

        if SETTINGS['animate']:
            self.control.setAnimations([
                ('WindowOpen', 'effect=slide start=%d time=1000 tween=cubic easing=in' % width,),
                ('WindowClose', 'effect=slide end=%d time=1000 tween=cubic easing=in' % width,)
            ])

    def _start_ffmpeg(self):
        executable = find_ffmpeg()
        if not executable:
            raise RuntimeError('FFmpeg Tools executable not found. Install FFmpeg Tools from the CoreELEC repository.')
        log('Using FFmpeg executable: {}'.format(executable), DEBUG)
        fps = max(1, min(20, int(round(1000.0 / SETTINGS['interval']))))
        command = [
            executable, '-hide_banner', '-nostdin', '-loglevel', 'error',
            '-rtsp_transport', 'tcp', '-i', self.stream_url,
            '-an', '-vf', 'fps={}'.format(fps), '-q:v', '5',
            '-start_number', '1', '-f', 'image2', self.frame_pattern
        ]
        self.ffmpeg_log = open(os.path.join(self.tmpdir, 'ffmpeg.log'), 'ab')
        try:
            self.ffmpeg_process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=self.ffmpeg_log
            )
        except Exception:
            self.ffmpeg_log.close()
            self.ffmpeg_log = None
            raise
        log('Started RTSP preview for camera {}'.format(self.camera_name), DEBUG)

    def _update_frames(self):
        while self.isRunning:
            frame_path = os.path.join(
                self.tmpdir, 'frame_{:06d}.jpg'.format(self.frame_index)
            )
            if os.path.isfile(frame_path):
                try:
                    first_size = os.path.getsize(frame_path)
                    xbmc.sleep(30)
                    if first_size > 0 and os.path.isfile(frame_path):
                        if os.path.getsize(frame_path) == first_size:
                            self.control.setImage(frame_path, False)
                            # Keep a rolling buffer so long-running overlays do not fill the disk.
                            old_index = self.frame_index - 8
                            if old_index > 0:
                                old_path = os.path.join(
                                    self.tmpdir, 'frame_{:06d}.jpg'.format(old_index)
                                )
                                try:
                                    os.remove(old_path)
                                except OSError:
                                    pass
                            self.frame_index += 1
                            continue
                except Exception as error:
                    log('Unable to display RTSP frame: {}'.format(error), xbmc.LOGWARNING)

            if self.ffmpeg_process and self.ffmpeg_process.poll() is not None:
                log('FFmpeg exited while previewing {}'.format(self.camera_name), xbmc.LOGWARNING)
                self.isRunning = False
                break
            xbmc.sleep(40)

    def start(self):
        try:
            with open(self.lock_file, 'w') as lock:
                lock.write(str(time.time()))
        except Exception as error:
            log('Could not create overlay lock file: {}'.format(error), xbmc.LOGDEBUG)

        self.show()
        self.isRunning = True
        try:
            self._start_ffmpeg()
        except Exception as error:
            log('Could not start FFmpeg RTSP preview: {}'.format(error), xbmc.LOGERROR)
            xbmcgui.Dialog().notification(
                'Frigate',
                'Unable to start preview. Install FFmpeg Tools and restart Kodi.',
                xbmcgui.NOTIFICATION_ERROR, 5000
            )
            self.isRunning = False
            self.close()
            self.cleanup()
            return

        self.update_thread = Thread(target=self._update_frames)
        self.update_thread.daemon = True
        self.update_thread.start()

        start_time = time.time()
        last_lock_check = start_time
        try:
            while self.isRunning:
                now = time.time()
                if SETTINGS['autoClose'] and (now - start_time) * 1000 > SETTINGS['duration']:
                    break

                if now - last_lock_check >= 1.0:
                    last_lock_check = now
                    try:
                        with open(self.lock_file, 'r') as lock:
                            lock_time = float(lock.read().strip())
                        if now - lock_time < 2:
                            start_time = now
                            log('Extended overlay duration for {}'.format(self.camera_name), DEBUG)
                    except (IOError, ValueError):
                        pass

                if self.ffmpeg_process and self.ffmpeg_process.poll() is not None:
                    break
                xbmc.sleep(200)
        finally:
            self.isRunning = False
            try:
                self.close()
            except Exception:
                pass
            self.cleanup()

    def cleanup(self):
        if self.update_thread and self.update_thread.is_alive():
            self.update_thread.join(timeout=1.0)

        if self.ffmpeg_process:
            try:
                if self.ffmpeg_process.poll() is None:
                    self.ffmpeg_process.terminate()
                    try:
                        self.ffmpeg_process.wait(timeout=2)
                    except Exception:
                        self.ffmpeg_process.kill()
                self.ffmpeg_process = None
            except Exception as error:
                log('Error stopping FFmpeg: {}'.format(error), xbmc.LOGDEBUG)

        if self.ffmpeg_log:
            try:
                self.ffmpeg_log.close()
            except Exception:
                pass
            self.ffmpeg_log = None

        try:
            if os.path.exists(self.lock_file):
                os.remove(self.lock_file)
        except OSError:
            pass
        try:
            for filename in os.listdir(self.tmpdir):
                try:
                    os.remove(os.path.join(self.tmpdir, filename))
                except OSError:
                    pass
            os.rmdir(self.tmpdir)
        except OSError:
            pass

    def onAction(self, action):
        if action in (
            ACTION_PREVIOUS_MENU, ACTION_STOP, ACTION_BACKSPACE, ACTION_NAV_BACK
        ):
            self.isRunning = False


if __name__ == '__main__':
    if not camera_name:
        log('No camera specified. Use camera=<name>.', xbmc.LOGERROR)
        xbmcgui.Dialog().notification(
            'Frigate', 'No camera specified', xbmcgui.NOTIFICATION_ERROR, 3000
        )
        sys.exit(1)

    streams = get_camera_streams(__addon__)
    stream_url = streams.get(camera_name)
    if not stream_url:
        log('No RTSP mapping configured for camera {}'.format(camera_name), xbmc.LOGERROR)
        xbmcgui.Dialog().notification(
            'Frigate', 'No RTSP mapping for camera {}'.format(camera_name),
            xbmcgui.NOTIFICATION_WARNING, 4000
        )
        sys.exit(1)

    safe_name = ''.join(
        char if char.isalnum() or char in '._-' else '_'
        for char in camera_name
    )
    lock_file = os.path.join(
        __profile__, 'overlay_active_{}.lock'.format(safe_name)
    )
    if os.path.exists(lock_file):
        try:
            with open(lock_file, 'w') as lock:
                lock.write(str(time.time()))
            log('Overlay already active for {}; extended its duration'.format(camera_name), DEBUG)
            sys.exit(0)
        except Exception:
            pass

    preview = CamPreviewDialog(camera_name, stream_url)
    try:
        preview.start()
    except Exception as error:
        log('Camera preview failed: {}'.format(error), xbmc.LOGERROR)
        xbmcgui.Dialog().notification(
            'Frigate', 'Failed to display camera {}'.format(camera_name),
            xbmcgui.NOTIFICATION_ERROR, 4000
        )
