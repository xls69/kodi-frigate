# Kodi Frigate MQTT + RTSP Integration

Kodi add-on for Frigate NVR. It receives detection events over MQTT and displays the matching camera from a locally configured go2rtc RTSP restream. This version does not use the Frigate HTTP API.

![Frigate screensaver showing multiple cameras](img/kodifrigatescreensaver.png)

![Camera overlay during Kodi playback](img/kodifrigatemovieoverlay.png)

## Features

- MQTT subscription to the Frigate events topic
- Configurable object, confidence, event-type, and camera filters
- Local mapping from Frigate camera names to go2rtc stream names
- Authenticated RTSP URL construction, including escaped credentials
- Animated camera preview over current Kodi playback
- Video add-on for browsing and playing configured cameras
- Frigate camera screensaver with direct single-camera playback or a 2–4 camera FFmpeg grid
- English and German settings labels
- Automatic MQTT reconnection

## Requirements

- Kodi 19 (Matrix) or later
- Frigate publishing events to an MQTT broker reachable from Kodi
- go2rtc RTSP restream reachable from Kodi (normally port 8554)
- FFmpeg command-line executable for detection previews and multi-camera screensaver mode
  - On CoreELEC, install **FFmpeg Tools** from the CoreELEC repository. The add-on checks the program add-on and its standard installation path automatically.

The add-on does not need the Frigate HTTP API or web UI ports 5000 or 8971.

## Installation

### Build a release ZIP from source

The repository includes **build-release.sh** to package the add-on.

1. Clone the repository and enter the checkout:

   ~~~sh
   git clone https://github.com/xls69/kodi-frigate.git
   cd kodi-frigate
   ~~~

2. Run the build script:

   ~~~sh
   ./build-release.sh
   ~~~

3. The script reads the add-on version from **addon.xml**, stages the add-on in a temporary **build/kodi-frigate/** directory, and creates a ZIP named **service.kodi.frigate-VERSION.zip** one directory above the repository checkout. The temporary build directory is removed when packaging finishes.

   The build script requires **rsync** and **zip**.

4. In Kodi, select **Settings → Add-ons → Install from zip file**, browse to the generated ZIP, and install it.

### Build and install manually

For a quick local package without the release script, run this from the repository root:

~~~sh
zip -r ../service.kodi.frigate-manual.zip . \
  -x '.git/*' 'build/*' '*.pyc' '__pycache__/*' '.DS_Store' '*.zip' 'build-release.sh'
~~~

Then install the generated ZIP in Kodi using **Settings → Add-ons → Install from zip file**.

## Configuration

Open **Settings → Add-ons → My add-ons → Services → Frigate NVR Integration → Configure**.

### RTSP stream settings

![RTSP stream settings](img/kodifrigatesettingsfrigate.png)

- **RTSP Host or IP address**: Hostname or IP address where go2rtc listens.
- **RTSP Port**: go2rtc RTSP port, normally 8554.
- **RTSP Username / Password**: Optional go2rtc credentials.
- **Camera stream mapping**: Comma-separated Frigate camera names and go2rtc stream names.

Example:

~~~text
dahua=dahua_1
front_door,garage=garage_main
~~~

The name on the left must match the camera name in the Frigate MQTT event. The name on the right must match the stream name exposed by go2rtc. When both names are identical, the shorter form is accepted.

The add-on constructs authenticated RTSP URLs and URL-escapes credentials and stream names.

### MQTT settings

![MQTT settings](img/kodifrigatesettingsmqtt.png)

- **MQTT Host**: Hostname or IP address of the broker.
- **MQTT Port**: MQTT broker port, normally 1883.
- **MQTT Username / Password**: Optional broker credentials.
- **MQTT Topic Prefix**: Topic prefix used by Frigate, normally **frigate**. The add-on subscribes to **PREFIX/events**.

### Detection settings

![Detection settings](img/kodifrigatesettingsdetection.png)

- **Trigger Objects**: Comma-separated labels such as **person,car,dog,cat**.
- **Minimum Confidence**: Threshold from 0 to 100; default is 70.
- **Trigger on New Events Only**: When enabled, ignores update and end events.
- **Trigger Cameras**: Optional comma-separated list of Frigate camera names; blank means all cameras.

The MQTT camera filter is independent of the RTSP mapping. A detected camera must have a matching local RTSP mapping to display video.

### Display settings

![Display settings](img/kodifrigatesettingsdisplay.png)

- **Camera Window Width / Height**: Preview dimensions in pixels (defaults: 640 × 480).
- **RTSP Preview Frame Interval**: Time between generated preview frames in milliseconds; lower values increase frame rate and CPU/network use.
- **Auto-close Camera Overlay / Display Duration**: Whether the preview closes automatically and how long it remains visible.
- **Window Padding**: Minimum inset from the edges of the display area.
- **Animate Camera on Open/Close**: Enables the slide animation.
- **Camera Aspect Ratio**: Stretch, scale up (crop), or scale down (preserve the full image with possible black bars).

The preview is centered within Kodi's dialog area. For a 1920 × 1080 display, the width and height can be set to 1920 and 1080 for a full-screen preview; the available area and padding constrain the final control size.

### Screensaver settings

![Screensaver settings](img/kodifrigatesettingsscreensaver.png)

Select **Frigate NVR Integration** as Kodi's screensaver in **Settings → Interface → Screensaver**, then configure:

- **Number of Cameras**: Display 1, 2, 3, or 4 cameras at once.
  - 1 camera: Direct full-screen Kodi RTSP playback; no FFmpeg grid is used.
  - 2 cameras: Side-by-side grid.
  - 3 cameras: Three-camera horizontal grid.
  - 4 cameras: 2 × 2 grid.
- **Camera Cycle Interval**: How often to move to the next camera or group of cameras (default: 10 seconds).
- **Screensaver Cameras**: Optional comma-separated camera list; blank means all configured cameras.

The screensaver uses the same local RTSP mappings as the detection overlay. User activity dismisses it.

## How it works

### Detection overlay

1. The background service connects to the MQTT broker and subscribes to **frigate/events** (or the configured topic prefix).
2. When Frigate publishes a detection event, the add-on applies the event-type, camera, object, and confidence filters.
3. The Frigate camera name is looked up in the local camera-to-go2rtc mapping.
4. Kodi launches the preview script. FFmpeg reads the go2rtc RTSP stream and writes JPEG frames to a temporary directory.
5. Kodi refreshes the image control with those frames, leaving the current movie or TV playback running behind the overlay.
6. The preview closes when its configured duration expires. A new detection for the same camera extends the active overlay.

### Video add-on

![Camera list in Kodi video add-ons](img/kodifrigatecameralist.png)

The video add-on lists the cameras in the local RTSP mapping. Select a camera for direct RTSP playback, or use the context menu to open the camera preview overlay without replacing current playback.

### Screensaver

Kodi starts the Frigate screensaver when its configured idle screensaver activates. One-camera mode plays the RTSP stream directly. Multi-camera modes use FFmpeg to compose a 1920 × 1080 grid and play it through a named pipe. When there are more configured cameras than the selected display count, the screensaver advances through them at the configured interval.

## MQTT behavior and network ports

- MQTT: The add-on connects to the configured broker (normally port 1883) and subscribes to **PREFIX/events**. If the initial connection fails, the service retries every 30 seconds. An established Paho client automatically reconnects after an unexpected disconnect.
- RTSP: Kodi reads the configured go2rtc restream (normally port 8554).
- Frigate HTTP API: Not used. Ports 5000 and 8971 are not required.

## Troubleshooting

### MQTT does not connect

- Verify the broker host, port, username, and password.
- Check that the topic prefix matches Frigate's configuration.
- Check Kodi's log for **[Frigate]** messages, including connection and retry messages.

### A detection arrives but no preview opens

- Confirm the event's camera name matches the left side of a camera mapping exactly.
- Confirm that the event label is included in **Trigger Objects** and its score meets **Minimum Confidence**.
- Verify the RTSP stream is reachable from the Kodi device.
- Confirm FFmpeg is installed and executable. On CoreELEC, install **FFmpeg Tools**.
- Check the preview's **ffmpeg.log** in the add-on profile directory.

### A camera appears in the video add-on but does not play

- Confirm the go2rtc stream name on the right side of the mapping exists.
- Verify the RTSP host, port, and optional credentials.
- Test the RTSP URL from the Kodi device.

### Screensaver problems

- For one-camera mode, verify the RTSP stream is reachable and can be played directly by Kodi.
- For multi-camera mode, verify FFmpeg is installed and check **special://temp/frigate-screensaver-ffmpeg.log**.
- Check Kodi's log for **[Frigate Screensaver]** messages.
- Try one-camera mode first to separate RTSP playback problems from FFmpeg grid problems.

## Manual testing

You can trigger the preview from Kodi without waiting for a detection:

~~~text
RunScript(service.kodi.frigate,camera=dahua)
~~~

To override the preview duration (milliseconds):

~~~text
RunScript(service.kodi.frigate,camera=dahua,duration=30000)
~~~

Replace **dahua** with the Frigate camera name on the left side of the local camera mapping.

## MQTT event structure

Frigate publishes events to **PREFIX/events**. The add-on uses the event type and the **after** object's camera, label, and score fields. A simplified example:

~~~json
{
  "type": "new",
  "before": {},
  "after": {
    "camera": "dahua",
    "label": "person",
    "score": 0.85
  }
}
~~~

## Development and project layout

The key files are:

~~~text
kodi-frigate/
├── addon.xml
├── build-release.sh
├── default.py              # RTSP preview overlay
├── ffmpeg_utils.py         # FFmpeg executable discovery
├── mqtt_listener.py        # MQTT event parsing and filters
├── plugin.py               # Kodi video add-on
├── screensaver.py          # RTSP screensaver
├── service.py              # Background MQTT service
├── stream_config.py        # Local camera-to-RTSP URL mapping
├── resources/
│   ├── settings.xml
│   ├── language/
│   │   ├── English/
│   │   └── German/
│   └── skins/default/1080i/
│       └── screensaver-frigate.xml
├── img/
├── icon.png
├── loading.gif
└── README.md
~~~

The release version is defined in **addon.xml**. Update it before creating a new release ZIP with **build-release.sh**.

## Credits

This add-on is based on the original [Security Cam Overlay](https://github.com/RyanMelenaNoesis/XbmcSecurityCamOverlayAddOn) project by Ryan Melena and Paulemann, adapted for Frigate MQTT and go2rtc RTSP integration.

## Links

- [Frigate NVR documentation](https://docs.frigate.video/)
- [Frigate MQTT integration](https://docs.frigate.video/integrations/mqtt/)
- [go2rtc project](https://github.com/AlexxIT/go2rtc)
- [Kodi add-on development](https://kodi.wiki/view/Add-on_development)

## License

This project maintains the same license as the original Security Cam Overlay add-on.
