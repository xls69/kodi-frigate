#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""RTSP camera screensaver using the configured go2rtc stream mapping."""

import os
import sys
import subprocess
import threading
import time

import xbmc
import xbmcaddon
import xbmcgui

if sys.version_info[0] >= 3:
    from xbmcvfs import translatePath
else:
    from xbmc import translatePath

addon = xbmcaddon.Addon('service.kodi.frigate')
addon_path = translatePath(addon.getAddonInfo('path'))
if isinstance(addon_path, bytes):
    addon_path = addon_path.decode('utf-8')
sys.path.insert(0, addon_path)

from stream_config import get_camera_streams
from ffmpeg_utils import find_ffmpeg


class FrigateScreensaver(xbmcgui.WindowXML):
    """Display one RTSP stream directly or combine 2-4 streams with FFmpeg."""

    def __init__(self, *args, **kwargs):
        super(FrigateScreensaver, self).__init__(*args, **kwargs)
        self.addon = xbmcaddon.Addon('service.kodi.frigate')
        self.cameras = []
        self.camera_index = 0
        self.cycle_timer = 0
        self.cycle_interval = 10
        self.num_cameras = 1
        self.running = False
        self.initialized = False
        self.cycle_thread = None
        self.ffmpeg_process = None
        self.pipe_path = None
        self.player = xbmc.Player()

    def onInit(self):
        xbmc.log('[Frigate Screensaver] Window initialized', xbmc.LOGDEBUG)

    def init_screensaver(self):
        xbmc.log('[Frigate Screensaver] Initializing RTSP screensaver', xbmc.LOGINFO)
        try:
            streams = get_camera_streams(self.addon)
            camera_filter = [
                value.strip().lower()
                for value in (self.addon.getSetting('screensaver_cameras') or '').split(',')
                if value.strip()
            ]
            if camera_filter:
                self.cameras = [
                    (name, url) for name, url in sorted(streams.items())
                    if name.lower() in camera_filter
                ]
            else:
                self.cameras = sorted(streams.items())

            if not self.cameras:
                xbmc.log('[Frigate Screensaver] No RTSP camera mappings configured', xbmc.LOGWARNING)
                return

            count_setting = int(self.addon.getSetting('screensaver_camera_count') or '0')
            self.num_cameras = max(1, min(4, count_setting + 1, len(self.cameras)))
            self.cycle_interval = max(
                5, int(self.addon.getSetting('screensaver_cycle_interval') or '10')
            )
            self.cycle_timer = self.cycle_interval

            self.running = True
            if self.num_cameras == 1:
                self._play_single_camera()
            else:
                self._start_ffmpeg()

            self.cycle_thread = threading.Thread(target=self._cycle_thread)
            self.cycle_thread.daemon = True
            self.cycle_thread.start()
            self.initialized = True
            xbmc.log(
                '[Frigate Screensaver] Loaded {} streams; showing {} at a time'.format(
                    len(self.cameras), self.num_cameras
                ), xbmc.LOGINFO
            )
        except Exception as error:
            self.running = False
            xbmc.log('[Frigate Screensaver] Initialization failed: {}'.format(error), xbmc.LOGERROR)
            import traceback
            xbmc.log(traceback.format_exc(), xbmc.LOGERROR)

    def _play_single_camera(self):
        if not self.cameras:
            return
        camera_name, stream_url = self.cameras[self.camera_index]
        item = xbmcgui.ListItem(path=stream_url)
        item.setProperty('IsPlayable', 'true')
        item.setInfo('video', {'title': camera_name})
        xbmc.log('[Frigate Screensaver] Starting RTSP playback for {}'.format(camera_name), xbmc.LOGINFO)
        self.player.play(stream_url, item, windowed=False)

    def _start_ffmpeg(self):
        self._stop_ffmpeg()
        cameras_to_display = []
        for offset in range(min(self.num_cameras, len(self.cameras))):
            index = (self.camera_index + offset) % len(self.cameras)
            cameras_to_display.append(self.cameras[index])
        if not cameras_to_display:
            return

        if self.num_cameras == 2:
            grid_cols, grid_rows = 2, 1
        elif self.num_cameras == 3:
            grid_cols, grid_rows = 3, 1
        else:
            grid_cols, grid_rows = 2, 2

        kodi_temp = translatePath('special://temp/')
        if isinstance(kodi_temp, bytes):
            kodi_temp = kodi_temp.decode('utf-8')
        if not os.path.isdir(kodi_temp):
            os.makedirs(kodi_temp)

        self.pipe_path = os.path.join(
            kodi_temp, 'frigate_screensaver_{}.ts'.format(os.getpid())
        )
        log_path = os.path.join(kodi_temp, 'frigate-screensaver-ffmpeg.log')
        if os.path.exists(self.pipe_path):
            os.remove(self.pipe_path)
        if not hasattr(os, 'mkfifo'):
            xbmc.log('[Frigate Screensaver] Multi-camera mode requires named-pipe support', xbmc.LOGERROR)
            return
        os.mkfifo(self.pipe_path, 0o600)

        ffmpeg_executable = find_ffmpeg()
        if not ffmpeg_executable:
            xbmc.log('[Frigate Screensaver] FFmpeg Tools executable not found; install FFmpeg Tools from the CoreELEC repository', xbmc.LOGERROR)
            return
        command = [ffmpeg_executable, '-hide_banner', '-nostdin', '-y', '-threads', '5']
        for camera_name, stream_url in cameras_to_display:
            command.extend(['-rtsp_transport', 'tcp', '-i', stream_url])

        cell_width = 1920 // grid_cols
        cell_height = 1080 // grid_rows
        filter_parts = []
        for index in range(len(cameras_to_display)):
            filter_parts.append(
                '[{}:v]scale={}:{}:force_original_aspect_ratio=decrease,'
                'pad={}:{}:(ow-iw)/2:(oh-ih)/2:color=black[v{}]'.format(
                    index, cell_width, cell_height, cell_width, cell_height, index
                )
            )
        inputs = ''.join('[v{}]'.format(index) for index in range(len(cameras_to_display)))
        if grid_cols == 2 and grid_rows == 1:
            layout = '0_0|w0_0'
        elif grid_cols == 3:
            layout = '0_0|w0_0|w0+w1_0'
        else:
            layout = '0_0|w0_0|0_h0|w0_h0'
        filter_complex = (
            ';'.join(filter_parts)
            + ';{}xstack=inputs={}:layout={}:fill=black[stacked];'
              '[stacked]pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black[out]'
        ).format(inputs, len(cameras_to_display), layout)

        command.extend([
            '-filter_complex', filter_complex, '-map', '[out]', '-an',
            '-f', 'mpegts', '-codec:v', 'mpeg2video',
            '-b:v', '8M', '-maxrate', '8M', '-bufsize', '4M',
            '-r', '30', self.pipe_path
        ])

        xbmc.log(
            '[Frigate Screensaver] Starting FFmpeg grid for {} cameras'.format(
                len(cameras_to_display)
            ), xbmc.LOGINFO
        )
        try:
            player_thread = threading.Thread(target=self._start_player)
            player_thread.daemon = True
            player_thread.start()
            time.sleep(0.5)
            with open(log_path, 'ab') as log_file:
                self.ffmpeg_process = subprocess.Popen(
                    command, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=log_file
                )
        except Exception as error:
            xbmc.log('[Frigate Screensaver] Could not start FFmpeg grid: {}'.format(error), xbmc.LOGERROR)
            self.ffmpeg_process = None
            if self.pipe_path and os.path.exists(self.pipe_path):
                os.remove(self.pipe_path)
            self.pipe_path = None

    def _start_player(self):
        if not self.pipe_path:
            return
        try:
            item = xbmcgui.ListItem(path=self.pipe_path)
            item.setProperty('IsPlayable', 'true')
            item.setContentLookup(False)
            self.player.play(self.pipe_path, item, windowed=False)
        except Exception as error:
            xbmc.log('[Frigate Screensaver] Could not start grid player: {}'.format(error), xbmc.LOGERROR)

    def _stop_ffmpeg(self):
        if self.player and self.player.isPlaying():
            try:
                self.player.stop()
            except Exception:
                pass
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
                xbmc.log('[Frigate Screensaver] Error stopping FFmpeg: {}'.format(error), xbmc.LOGDEBUG)
        if self.pipe_path and os.path.exists(self.pipe_path):
            try:
                os.remove(self.pipe_path)
            except OSError:
                pass
            self.pipe_path = None

    def _cycle_cameras(self):
        if len(self.cameras) <= self.num_cameras:
            return
        self.camera_index = (self.camera_index + self.num_cameras) % len(self.cameras)
        if self.num_cameras == 1:
            self._play_single_camera()
        else:
            self._start_ffmpeg()

    def _cycle_thread(self):
        start_time = time.time()
        while self.running:
            xbmc.sleep(1000)
            if not self.running:
                break
            if time.time() - start_time > 3 and xbmc.getGlobalIdleTime() < 3:
                xbmc.log('[Frigate Screensaver] User activity detected; exiting', xbmc.LOGINFO)
                self.running = False
                self._stop_ffmpeg()
                try:
                    self.close()
                except Exception:
                    pass
                break
            self.cycle_timer -= 1
            if self.cycle_timer <= 0:
                self._cycle_cameras()
                self.cycle_timer = self.cycle_interval

    def onAction(self, action):
        self.running = False
        self._stop_ffmpeg()
        try:
            self.close()
        except Exception:
            pass


if __name__ == '__main__':
    screensaver = FrigateScreensaver(
        'screensaver-frigate.xml', addon.getAddonInfo('path'), 'default', '1080i'
    )
    screensaver.init_screensaver()
    if screensaver.initialized:
        screensaver.show()
        startup_time = time.time()
        while screensaver.running:
            if time.time() - startup_time > 15 and not screensaver.player.isPlaying():
                xbmc.log('[Frigate Screensaver] Player stopped; ending screensaver', xbmc.LOGWARNING)
                screensaver.running = False
                break
            xbmc.sleep(1000)

    screensaver.running = False
    if screensaver.cycle_thread and screensaver.cycle_thread.is_alive():
        screensaver.cycle_thread.join(timeout=2)
    screensaver._stop_ffmpeg()
    try:
        screensaver.close()
    except Exception:
        pass
    del screensaver
