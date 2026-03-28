# Focus Lock 🔒📱

An aggressive, intelligent desktop app that forces you to stay focused by locking out your screen with a distraction video if you pull out your phone while working.

Built with Python, OpenCV, and MediaPipe AI. Currently supports macOS.

## How It Works

Focus Lock runs in the background and uses your webcam to monitor your posture locally (no cloud processing, entirely secure). 

If it detects that you've dropped your head and raised your hands (a classic "doom-scrolling" posture) for 3 seconds, it forcefully overrides your screen by blasting a looping video via **QuickTime Player**. The distraction video will disappear immediately once it detects that you have sat back upright and focused on your screen again.

If you provide a **folder** of videos, it will act as a playlist and cycle through them randomly each time you get distracted!

## 🌐 Web Version (No Installation Required)

Don't want to install Python? There is a lightweight, purely browser-based version of the app!

1. Open `index.html` in Chrome, Firefox, or Edge.
2. Allow camera permissions when prompted.
3. Click **Start Camera**.
4. You can even upload your own local video through the Web UI to play when distracted.

> **Limitations of Web Version**: Due to browser security sandboxes, the web version cannot aggressively popup over other applications like the native Python script does. You must keep the browser tab visible.

## Prerequisites

- MacOS 12+ (Apple Silicon supported natively)
- Python 3.9 - 3.12 
- A webcam

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/yourusername/focus-lock.git
   cd focus-lock
   ```

2. Create a virtual environment and activate it:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Install the dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. The first time you run the script, it will automatically download the lightweight `pose_landmarker_lite.task` model (~5MB) directly from Google.

## Usage

```bash
python focus_lock.py --video /path/to/your/custom_video.mp4
```

> **Note**: You will likely need to grant your Terminal app **Camera Permissions** inside `System Settings -> Privacy & Security -> Camera` the first time you run it.

### Commands & Options

| Argument | Default | Description |
|---|---|---|
| `--video` | `default.mp4` | The absolute path to a video file, or a folder containing multiple videos, to trigger. |
| `--camera` | `0` | Camera hardware index. Try `1` or `2` if your Mac connects to an iPhone Continuity Camera. |
| `--debounce` | `3.0` | Seconds you must hold a "distracted" posture before the alarm triggers. |
| `--restore-debounce` | `1.0` | Seconds you must hold a "focused" posture to close the alarm. |

## Security & Privacy 🔐

- **Zero Network Traffic**: The entire MediaPipe AI pipeline runs locally on your machine. Absolutely zero frames or data are sent to the cloud.
- **Sandboxed Subprocess**: The script uses secure parameter arrays for OS-level control via `subprocess.Popen`, preventing any malicious shell injection.
- **Safe Quit**: Uses safe AppleScript automation to specifically target and quit `QuickTime Player` natively.

## License

MIT License
