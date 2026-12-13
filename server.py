"""Serve Hand Mood locally and send opted-in webcam frames to Jev."""
import base64
import json
import os
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", 8790))
MAX_FRAME_BYTES = 1024 * 1024

# key → (emoji, label, what Jev reads, mood -2..+2)
SIGNS = {
    "middle_finger": ("🖕", "Middle finger", "middle finger raised alone, flipping someone off (the other fingers folded)", -2),
    "thumbs_down": ("👎", "Thumbs down", "thumbs down: fist with the thumb pointing down", -2),
    "facepalm": ("🤦", "Facepalm", "a hand covering the face or forehead, facepalm", -1),
    "fist": ("✊", "Fist", "closed fist held up, no finger extended", -1),
    "stop": ("✋", "Stop", "one flat open palm facing the camera, fingers together, like 'stop'", -1),
    "pinched": ("🤌", "Pinched fingers", "all five fingertips pinched together pointing up (Italian 'what do you want')", 0),
    "point_at_you": ("🫵", "Pointing at you", "index finger pointing straight at the camera / the viewer", 0),
    "point_up": ("☝️", "Pointing up", "only the index finger extended, pointing up", 0),
    "crossed": ("🤞", "Fingers crossed", "fingers crossed: the middle finger wrapped over the index finger", 1),
    "pray": ("🙏", "Please / thanks", "both palms pressed together, praying / please / thank you", 1),
    "ok": ("👌", "OK", "OK sign: thumb and index fingertip touching in a circle, other three fingers up", 1),
    "wave": ("👋", "Wave", "open hand with fingers spread, waving hello", 1),
    "peace": ("✌️", "Peace", "peace / victory sign: index and middle finger up in a V, apart", 2),
    "thumbs_up": ("👍", "Thumbs up", "thumbs up: fist with the thumb pointing up", 2),
    "rock": ("🤘", "Rock on", "rock on / devil horns: index and pinky up, middle and ring folded", 2),
    "call_me": ("🤙", "Call me", "call me / shaka: thumb and pinky out, the three middle fingers folded", 2),
    "flex": ("💪", "Flex", "arm bent and flexing the bicep", 2),
    "raised_hands": ("🙌", "Celebrate", "both hands raised up in the air, celebrating", 2),
    "heart": ("🫶", "Heart hands", "heart hands: two hands together forming a heart shape", 2),
    "none": ("", "No sign", "no hand sign: no hand in view, or a relaxed hand not making any deliberate sign", 0),
}
INSTR = ("A person is in front of their webcam in `photo`. Which hand sign or hand gesture are they "
         "deliberately making? Pick the single clearest match.")


KEY = os.environ.get("TYPESAFE_API_KEY", "").strip()


def ask_jev(jpeg: bytes):
    ref = str(uuid.uuid4())
    body = {"model": "jev-1.14.0", "state": {"photo": ref},
            "assets": {ref: {"type": "image", "format": "jpg", "data_base64": base64.b64encode(jpeg).decode()}},
            "questions": {"sign": {"type": "choice", "instructions": INSTR,
                                   "criteria": {k: v[2] for k, v in SIGNS.items()}}}}
    request = Request("https://api.typesafe.ai/v1/systemone", data=json.dumps(body).encode(),
                      headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json",
                               "TypeSafe-Danger-Zone-Images": "true"})
    started = time.monotonic()
    with urlopen(request, timeout=10) as response:
        j = json.load(response)
    ms = (time.monotonic() - started) * 1000
    a = j["answers"]["sign"]
    u = j.get("usage", {})
    cost = u.get("input_tokens", 0) * 0.042e-6 + u.get("output_tokens", 0) * 0.17e-6
    top = sorted(((v, k) for k, v in (a.get("probabilities") or {}).items()), reverse=True)[:3]
    return {"sign": a["choice"], "conf": a.get("confidence", 0), "ms": round(ms), "cost": cost,
            "top": [{"sign": k, "p": round(v, 2)} for v, k in top]}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.path = self.path.split("?", 1)[0]
        if self.path in ("/", "/index.html"):
            return self.send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if self.path == "/api/signs":
            return self.send(200, {k: {"emoji": v[0], "label": v[1], "mood": v[3]} for k, v in SIGNS.items()})
        if self.path == "/api/status":
            return self.send(200, {"camera_enabled": bool(KEY)})
        if self.path == "/test/list":  # ?test mode: sample frames as a fake webcam
            d = HERE / "test"
            return self.send(200, sorted(p.name for p in d.glob("*.jpg")) if d.exists() else [])
        if self.path.startswith("/test/") and self.path.endswith(".jpg"):
            name = unquote(self.path.removeprefix("/test/"))
            f = HERE / "test" / name
            if Path(name).name == name and f.is_file():
                return self.send(200, f.read_bytes(), "image/jpeg")
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/read":
            return self.send(404, {"error": "Unknown endpoint."})
        origin = self.headers.get("Origin")
        if origin and origin != f'http://{self.headers.get("Host")}':
            return self.send(403, {"error": "Open Hand Mood locally to use recognition."})
        if not KEY:
            return self.send(503, {"error": "Set TYPESAFE_API_KEY and restart the server to use the camera."})
        if self.headers.get_content_type() != "image/jpeg":
            return self.send(415, {"error": "Expected a JPEG frame."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 0 < size <= MAX_FRAME_BYTES:
            return self.send(413, {"error": "JPEG frames must be between 1 byte and 1 MiB."})
        self.connection.settimeout(10)
        try:
            frame = self.rfile.read(size)
        except TimeoutError:
            return self.send(408, {"error": "Timed out reading the frame."})
        if len(frame) != size or not frame.startswith(b"\xff\xd8"):
            return self.send(400, {"error": "Invalid JPEG frame."})
        try:
            result = ask_jev(frame)
        except HTTPError as error:
            return self.send(502, {"error": f"Jev returned HTTP {error.code}."})
        except (URLError, TimeoutError, ValueError, KeyError, TypeError):
            return self.send(502, {"error": "Jev is unavailable or returned an invalid response."})
        self.send(200, result)


if __name__ == "__main__":
    print(f"Hand Mood on http://localhost:{PORT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
