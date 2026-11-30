# Kodi Frigate MQTT + RTSP Integration

Kodi add-on for Frigate NVR. It receives detection events from MQTT and opens the matching camera stream from go2rtc over RTSP. This branch does not call the Frigate HTTP API and does not require Frigate web UI/API ports 5000 or 8971.

## Features

- MQTT subscription to the Frigate events topic
- Existing object, confidence, event-type, and camera filters
- Local mapping from Frigate camera names to go2rtc stream names
- Animated RTSP-fed camera preview over current Kodi playback
- Video add-on camera browser with direct RTSP playback
- One-camera direct screensaver playback or a 2-4 camera FFmpeg grid
- English and German settings labels

## Requirements

- Kodi 19 (Matrix) or later
- Frigate MQTT broker reachable from Kodi
- go2rtc RTSP restream reachable from Kodi, normally on port 8554
- FFmpeg command-line executable for the event preview and multi-camera screensaver. On CoreELEC, install **FFmpeg Tools** from the CoreELEC repository; the add-on detects its standard installation path automatically.

No Frigate HTTP API access is required.

## RTSP and MQTT configuration

Open Settings → Add-ons → My add-ons → Services → Frigate NVR Integration → Configure.

### RTSP Stream Settings

- RTSP Host or IP address: hostname/IP where go2rtc listens, e.g. 192.168.100.3
- RTSP Port: go2rtc RTSP port, normally 8554
- RTSP Username / Password: go2rtc RTSP credentials
- Camera stream mapping: comma-separated entries in the form frigate_camera_name=go2rtc_stream_name

Example:

~~~text
dahua=dahua_1
~~~

The name on the left must exactly match the camera name in the Frigate MQTT event. The name on the right must match the stream name exposed by go2rtc. When both names are the same, the shorter form is accepted:

~~~text
front_door,garage=garage_main
~~~

The add-on builds authenticated RTSP URLs automatically and URL-escapes the credentials and stream names.

### MQTT Configuration

- MQTT Host: hostname/IP of the broker
- MQTT Port: usually 1883
- MQTT Username / Password: optional broker credentials
- MQTT Topic Prefix: usually frigate; the add-on subscribes to <prefix>/events

### Detection Settings

- Trigger Objects: comma-separated labels such as person,car,dog,cat
- Minimum Confidence: threshold from 0-100 (default 70)
- Trigger on New Events Only: ignores update/end events when enabled
- Trigger Cameras: optional comma-separated camera list; blank means all cameras

The MQTT camera filter is independent of the RTSP mapping. A camera needs a matching RTSP mapping to display video.

## Preview and playback behavior

### Detection overlay

When a matching MQTT event arrives, the service starts the configured camera preview. FFmpeg reads the go2rtc RTSP stream and emits JPEG frames at the configured interval. Kodi refreshes the existing animated image overlay from those frames. This keeps the current movie/TV playback behind the overlay rather than replacing it with another Kodi player session.

- Window Width / Height: overlay dimensions
- RTSP preview frame interval: frame generation interval in milliseconds; lower values mean a higher frame rate and more CPU/network use
- Auto-close / Duration: automatically close the overlay after the selected number of seconds
- The preview is centered within the display area; Padding keeps it inset from screen edges. Animate and Aspect Ratio retain their existing behavior.

The event overlay is an RTSP-fed preview rather than a native Kodi video control. FFmpeg must be available as a command-line executable.

### Video plugin

The video plugin lists the camera mappings configured in the add-on and plays each RTSP URL directly. It no longer discovers cameras or retrieves thumbnails through Frigate.

### Screensaver

The screensaver uses the same configured mappings. One camera plays directly through Kodi; two to four cameras are combined into a grid by FFmpeg. Cameras cycle at the configured interval and user activity dismisses the screensaver.

## Example configuration

For a Frigate camera named dahua whose go2rtc stream is named dahua_1:

- RTSP host: 192.168.100.3
- RTSP port: 8554
- RTSP username: tv
- RTSP password: your go2rtc password
- Camera mapping: dahua=dahua_1
- MQTT host/port/credentials: your existing broker settings
- MQTT topic prefix: frigate

## Troubleshooting

### MQTT does not connect

- Verify the broker host, port, username and password.
- Check that the topic prefix is correct.
- Check Kodi's log for [Frigate] messages.

### An event is received but no preview opens

- Confirm that the event's after.camera name matches the left side of a camera mapping exactly.
- Test the matching RTSP URL from the Kodi device.
- Verify that FFmpeg Tools is installed on CoreELEC, or that FFmpeg is executable in PATH.
- Check Kodi's log and the preview ffmpeg.log under the add-on profile directory.

### A camera appears in the plugin but does not play

- Confirm that the go2rtc stream name on the right side of the mapping exists.
- Verify that port 8554 is reachable from Kodi.
- Check the RTSP username/password.

### Multi-camera screensaver does not start

- Verify that FFmpeg Tools is installed on CoreELEC, or that FFmpeg is executable in PATH.
- Check special://temp/frigate-screensaver-ffmpeg.log.
- Try single-camera screensaver mode first.

## Manual testing

From Kodi, run:

~~~text
RunScript(service.kodi.frigate,camera=dahua)
~~~

To override the preview duration in milliseconds:

~~~text
RunScript(service.kodi.frigate,camera=dahua,duration=30000)
~~~

Replace dahua with the Frigate camera name from your mapping.

## Network ports

The add-on needs only the MQTT broker port (usually 1883) and go2rtc RTSP port (usually 8554). It does not need Frigate HTTP API ports 5000 or 8971.

## License

This project maintains the same license as the original Security Cam Overlay add-on.
