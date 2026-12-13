# Hand Mood

Turn hand gestures into emoji and track them on a mood timeline. Try the interactive demo with sample gestures, or connect a webcam for live gesture recognition with TypeSafe Jev.

## Quick start

1. Install Python 3.10 or newer. The local server uses the Python standard library.
2. From this directory, run `python server.py`. On Windows, `py server.py` also works.
3. Open [Hand Mood](http://localhost:8790) and select **Try without a camera**. Pick a gesture in the guide to see it on the timeline.

## Live recognition

Set a TypeSafe API key in the terminal before starting the server.

```powershell
$env:TYPESAFE_API_KEY = 'your_key'
python server.py
```

```sh
export TYPESAFE_API_KEY='your_key'
python3 server.py
```

Select **Start camera**, allow camera access, and hold a gesture from the guide. Select **Stop** to release the camera. While the camera is active, the server sends JPEG frames to TypeSafe for recognition and keeps the API key server-side. Live recognition uses the Jev API and may incur charges. The on-screen cost is an estimate.

## History

Hand Mood keeps the latest 300 gestures in this browser. Demo gestures are marked in the exported JSON. Use **Export JSON** to download your history or **Clear history** to remove it from the browser. The server does not write new history files. If you ran an older version that created `moods.jsonl`, that file is separate from browser history.

The timeline scores gestures using a preset scale. To change the gesture definitions or scores, edit `SIGNS` in [server.py](server.py).
