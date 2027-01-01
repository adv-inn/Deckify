import asyncio
import base64
import hashlib
import json
import os
import secrets
import shutil
import signal
import socket
import ssl
import subprocess
import tarfile
import time
import urllib.parse
import urllib.request
from html import escape

import decky

# Decky Loader (PyInstaller) injects LD_LIBRARY_PATH pointing to its bundled
# libs which are older than the system's.  Subprocesses like openssl and
# librespot then load the wrong libssl/libcrypto and crash.  Strip it early.
os.environ.pop("LD_LIBRARY_PATH", None)

SETTINGS_FILE = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
LIBRESPOT_BIN = os.path.join(decky.DECKY_PLUGIN_DIR, "bin", "librespot")
CACHE_DIR = os.path.join(decky.DECKY_PLUGIN_RUNTIME_DIR, "cache")
LIBRESPOT_CREDENTIALS = os.path.join(CACHE_DIR, "credentials.json")

# Spotify Soloist, the official headless client. Its terms forbid redistribution,
# so it is downloaded from Spotify when the user sets it up.
SOLOIST_URL = "https://soloist-builds.spotifycdn.com/soloist_release_x86_64.tar.gz"
SOLOIST_DIR = os.path.join(decky.DECKY_PLUGIN_RUNTIME_DIR, "soloist")
SOLOIST_BIN = os.path.join(SOLOIST_DIR, "soloist")
SOLOIST_DATA_DIR = os.path.join(SOLOIST_DIR, "data")
SOLOIST_CACHE_DIR = os.path.join(SOLOIST_DIR, "cache")
SOLOIST_CACHE_MB = 1024
SOLOIST_EXPIRED = 10  # exit code: builds stop working 90 days after their build date
SOLOIST_CTL_UNREACHABLE = 2  # exit code: Soloist is still starting

ENGINE_NAMES = {"librespot": "librespot", "soloist": "Soloist"}
ENGINE_LOG_FILE = os.path.join(decky.DECKY_PLUGIN_LOG_DIR, "engine.log")
# Named after librespot so that an update can still stop the previous version's process.
ENGINE_PID_FILE = os.path.join(decky.DECKY_PLUGIN_RUNTIME_DIR, "librespot.pid")
ENGINE_MAX_RESTARTS = 5
ENGINE_STABLE_SECONDS = 60
ENGINE_TICK_SECONDS = 3
SUSPEND_GAP_SECONDS = 30  # a tick taking this long means the system was asleep

SSL_CERT = os.path.join(decky.DECKY_PLUGIN_RUNTIME_DIR, "cert.pem")
SSL_KEY = os.path.join(decky.DECKY_PLUGIN_RUNTIME_DIR, "key.pem")

DEFAULT_SETTINGS = {
    "device_name": "",
    "bitrate": 320,
    "spotify_client_id": "",
}

# Audio sockets of the deck user (UID 1000), which the plugin's environment lacks
USER_RUNTIME_DIR = "/run/user/1000"
PULSE_SERVER = f"unix:{USER_RUNTIME_DIR}/pulse/native"

SPOTIFY_AUTH_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_DEVICE_CODE_URL = "https://accounts.spotify.com/oauth2/device/authorize"
# librespot's own client ID, that of Spotify's desktop app. Spotify refuses librespot logins from other apps.
LIBRESPOT_CLIENT_ID = "65b708073fc0480ea92a077233ca87bd"
SPOTIFY_API_BASE = "https://api.spotify.com/v1"
SPOTIFY_SCOPES = "user-read-currently-playing user-read-playback-state user-modify-playback-state playlist-read-private playlist-read-collaborative user-library-read user-follow-read"
CURRENT_SCOPES_VERSION = 4
OAUTH_SERVER_PORT = 39281
DASHBOARD_PORT = 39282
DASHBOARD_DIR = os.path.join(decky.DECKY_PLUGIN_DIR, "dashboard", "dist")
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_BODY_BYTES = 64 * 1024

# Pages shown on the phone during setup
PAGE_LOGO = (
    '<svg viewBox="0 0 128 128" aria-hidden="true"><g fill="none" stroke="#13de9a" '
    'transform="matrix(1 0 -.085 1 5.44 0)"><path stroke-width="18" d="M15 20H61a44 44 0 0 1 0 88H15"/>'
    '<g stroke-linecap="round"><path stroke-width="14" d="M22 46Q50 39 78 52"/>'
    '<path stroke-width="13" d="M22 67Q46 60 69 72"/><path stroke-width="12" d="M22 87Q39 81 56 89"/></g></g></svg>'
)
PAGE_STYLE = """
* { box-sizing: border-box }
body { margin: 0; background: #0a3a2b; color: #eafbf3; font: 17px/1.5 system-ui, sans-serif }
main { max-width: 30rem; margin: 0 auto; padding: 2rem 1.5rem 3rem }
svg { display: block; width: 3.5rem }
h1 { margin: 1.25rem 0 1rem; font-size: 2rem; line-height: 1.15; letter-spacing: -.02em }
p { margin: 0 0 1rem }
ol { margin: 0 0 1.5rem; padding-left: 1.5rem }
li { margin-bottom: 1.25rem; padding-left: .25rem }
a { color: #13de9a }
code, input { display: block; width: 100%; margin-top: .5rem; padding: .875rem; border: 0; border-radius: 4px; font: inherit }
code { background: #06271c; font-size: 14px; overflow-wrap: anywhere; -webkit-user-select: all; user-select: all }
input { background: #eafbf3; color: #06271c }
button, .button { display: block; width: 100%; padding: 1rem; border: 0; border-radius: 4px; background: #13de9a; color: #06271c; font: inherit; font-weight: 700; text-align: center; text-decoration: none }
:focus-visible { outline: 3px solid #fff; outline-offset: 2px }
.error { padding: .875rem; border-radius: 4px; background: #ffdcd5; color: #5c1206 }
"""
SOLOIST_FORM = """
<p>Soloist is Spotify's own player. It gives you sound when Spotify refuses to send music to librespot.</p>
<form action="/soloist" method="post">
<ol>
<li>Open the <a href="https://developer.spotify.com/dashboard/soloist" target="_blank">Soloist page on Spotify for Developers</a> and generate an API key. This needs Spotify Premium.</li>
<li><label for="api_key">Paste the key here. It stays on your Deck.</label>
<input id="api_key" name="api_key" required maxlength="4096" autocapitalize="off" autocomplete="off" spellcheck="false"></li>
</ol>
<button>Save key</button>
</form>
"""

# SSL context for outgoing HTTPS requests (Spotify API).
# Root environments on SteamOS may not find system CA certs automatically.
_API_SSL_CTX: ssl.SSLContext | None = None
for _ca in ("/etc/ssl/certs/ca-certificates.crt", "/etc/ssl/cert.pem"):
    if os.path.isfile(_ca):
        _API_SSL_CTX = ssl.create_default_context(cafile=_ca)
        break
if _API_SSL_CTX is None:
    _API_SSL_CTX = ssl.create_default_context()


def _validate_image_url(url: str) -> None:
    parsed = urllib.parse.urlsplit(url)
    host = parsed.hostname or ""
    if (parsed.scheme != "https" or parsed.port not in (None, 443)
            or parsed.username is not None or parsed.password is not None
            or not host.endswith((".scdn.co", ".spotifycdn.com"))):
        raise ValueError("Only Spotify HTTPS image URLs are supported")


class _ImageRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_image_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch_spotify_image(url: str) -> tuple[str, bytes]:
    _validate_image_url(url)
    opener = urllib.request.build_opener(
        _ImageRedirectHandler(), urllib.request.HTTPSHandler(context=_API_SSL_CTX),
    )
    with opener.open(url, timeout=10) as response:
        content_type = response.headers.get_content_type()
        if content_type not in ("image/jpeg", "image/png", "image/webp", "image/gif", "image/avif"):
            raise RuntimeError("Spotify returned an unsupported image format")
        body = response.read(MAX_IMAGE_BYTES + 1)
        if len(body) > MAX_IMAGE_BYTES:
            raise RuntimeError("Spotify image exceeds the size limit")
        return content_type, body


def _image_url(images: list, width: int = 300) -> str | None:
    """Local address of the smallest image that is at least this wide, or of the largest one."""
    if not images:
        return None
    wide_enough = [image for image in images if (image.get("width") or 0) >= width]
    image = min(wide_enough, key=lambda image: image["width"], default=images[0])
    query = urllib.parse.urlencode({"url": image["url"]})
    return f"http://127.0.0.1:{DASHBOARD_PORT}/api/image?{query}"


def _next_offset(page: dict) -> int | None:
    """Where the next page starts. Spotify can leave gaps, so counting the rows would drift."""
    return page["offset"] + page["limit"] if page.get("next") else None


def _track_item(track: dict, context_uri: str) -> dict:
    """A playable row. It carries its context because librespot rejects bare track lists."""
    album = track.get("album") or {}
    return {
        "id": track.get("id"),
        "name": track.get("name", ""),
        "artist": ", ".join(a["name"] for a in track.get("artists", [])),
        "album": album.get("name", ""),
        "uri": track.get("uri", ""),
        "context_uri": context_uri,
        "duration_ms": track.get("duration_ms", 0),
        "image_url": _image_url(album.get("images") or []),
    }


def _page(title: str, body: str) -> str:
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{title} - Deckify</title><style>{PAGE_STYLE}</style></head>"
        f"<body><main>{PAGE_LOGO}<h1>{title}</h1>{body}</main></body></html>"
    )


def _load_settings() -> dict:
    try:
        with open(SETTINGS_FILE, "r") as f:
            saved = json.load(f)
        merged = {**DEFAULT_SETTINGS, **saved}
        # Older versions saved this fixed default without offering a name editor.
        if merged["device_name"] == "Steam Deck" and not saved.get("device_name_customized"):
            merged["device_name"] = ""
        return merged
    except Exception:
        return dict(DEFAULT_SETTINGS)


def _save_settings(settings: dict) -> None:
    os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
    with open(SETTINGS_FILE, "w") as f:
        json.dump(settings, f, indent=2)


def _get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
        finally:
            s.close()
    except Exception:
        return "127.0.0.1"


def _get_mdns_host() -> str:
    try:
        return f"{socket.gethostname()}.local"
    except Exception:
        return _get_lan_ip()


def _ensure_ssl_cert() -> tuple[ssl.SSLContext, None] | tuple[None, str]:
    if not os.path.isfile(SSL_CERT) or not os.path.isfile(SSL_KEY):
        decky.logger.info("SSL cert not found at %s, generating...", SSL_CERT)
        mdns_host = _get_mdns_host()
        os.makedirs(os.path.dirname(SSL_CERT), exist_ok=True)
        try:
            result = subprocess.run([
                "openssl", "req", "-x509", "-newkey", "rsa:2048",
                "-keyout", SSL_KEY, "-out", SSL_CERT,
                "-days", "3650", "-nodes",
                "-subj", f"/CN={mdns_host}",
                "-config", "/dev/null",
            ], capture_output=True, text=True)
            if result.returncode != 0:
                msg = f"openssl failed (code {result.returncode}): {result.stderr.strip()}"
                decky.logger.error(msg)
                return None, msg
        except Exception as e:
            msg = f"Failed to run openssl: {e}"
            decky.logger.error(msg)
            return None, msg
    else:
        decky.logger.info("SSL cert found at %s", SSL_CERT)
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(SSL_CERT, SSL_KEY)
        return ctx, None
    except Exception as e:
        msg = f"Failed to load SSL cert: {e}"
        decky.logger.error(msg)
        return None, msg


def _generate_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _spotify_token_request(params: dict, url: str = SPOTIFY_TOKEN_URL) -> dict:
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=10, context=_API_SSL_CTX) as resp:
        return json.loads(resp.read())


def _spotify_api_request(endpoint: str, token: str, method: str = "GET", params: dict | None = None, body: dict | None = None) -> dict | None:
    url = f"{SPOTIFY_API_BASE}/{endpoint}"
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    headers = {"Authorization": f"Bearer {token}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=10, context=_API_SSL_CTX) as resp:
        if resp.status == 204:
            return None
        raw = resp.read()
        if not raw or not raw.strip():
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None


def _parse_spotify_error(e: Exception) -> str:
    """Extract human-readable message from Spotify API error response."""
    if not isinstance(e, urllib.error.HTTPError):
        return str(e)
    try:
        body = json.loads(e.read())
        return body.get("error", {}).get("message", f"Spotify API error: {e.code}")
    except Exception:
        return f"Spotify API error: {e.code}"


async def _read_request(reader: asyncio.StreamReader) -> tuple[str, urllib.parse.SplitResult, bytes]:
    """Read one HTTP request: method, target and the whole body, however it was split up."""
    head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=10)
    request_line, *headers = head.decode("latin-1").split("\r\n")
    method, target, _ = request_line.split(" ", 2)
    fields = {name.lower(): value for name, _, value in (h.partition(":") for h in headers)}
    length = min(int(fields.get("content-length", 0)), MAX_BODY_BYTES)
    body = await asyncio.wait_for(reader.readexactly(length), timeout=10)
    return method, urllib.parse.urlsplit(target), body


async def _exec(fn, *args, timeout=10):
    """Run blocking I/O in executor with asyncio-level timeout (covers DNS)."""
    try:
        return await asyncio.wait_for(
            asyncio.get_event_loop().run_in_executor(None, fn, *args),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        raise TimeoutError(f"Request timed out after {timeout}s")


class AudioRefused(Exception):
    """Spotify will not hand librespot the keys to play this account's music."""


def _engine_command(engine: str, device_name: str, bitrate: int) -> list[str]:
    if engine == "soloist":
        return [
            SOLOIST_BIN,
            "--device-name", device_name,
            "--integrator-name", "Deckify",
            "--data-dir", SOLOIST_DATA_DIR,
            "--cache-dir", SOLOIST_CACHE_DIR,
            "--cache-size", str(SOLOIST_CACHE_MB),
            "--ws", "127.0.0.1:0",
        ]
    return [
        LIBRESPOT_BIN,
        "--name", device_name,
        "--device-type", "computer",
        "--bitrate", str(bitrate),
        "--backend", "pulseaudio",
        "--system-cache", CACHE_DIR,
    ]


def _engine_log_tail() -> bytes:
    with open(ENGINE_LOG_FILE, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - 8192))
        return f.read()


def _audio_refused() -> bool:
    """True once librespot was refused two audio keys without loading a track in between.

    One refusal can be a passing rate limit. After two, librespot would only
    keep skipping through the whole queue in silence.
    """
    since_last_track = _engine_log_tail().rpartition(b" ms) loaded")[2]
    return since_last_track.count(b"error audio key") >= 2


def _install_soloist() -> None:
    os.makedirs(SOLOIST_DIR, mode=0o700, exist_ok=True)
    staged = f"{SOLOIST_BIN}.new"
    with urllib.request.urlopen(SOLOIST_URL, timeout=30, context=_API_SSL_CTX) as response, \
            tarfile.open(fileobj=response, mode="r|gz") as archive:
        member = next((m for m in archive if os.path.basename(m.name) == "soloist" and m.isfile()), None)
        if member is None:
            raise RuntimeError("the download does not contain Soloist")
        with archive.extractfile(member) as source, open(staged, "wb") as target:
            shutil.copyfileobj(source, target)
    os.chmod(staged, 0o755)
    subprocess.run([staged, "--version"], check=True, capture_output=True, timeout=15)
    os.replace(staged, SOLOIST_BIN)


def _save_soloist_key(api_key: str) -> None:
    """Hand the key to Soloist over stdin; command arguments are visible to every process."""
    result = subprocess.run(
        [SOLOIST_BIN, "setup-api-key", "--data-dir", SOLOIST_DATA_DIR],
        input=f"{api_key}\n", capture_output=True, text=True, timeout=15,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Soloist rejected the API key")


def _soloist_ready() -> bool:
    return os.path.isfile(SOLOIST_BIN) and os.path.isdir(SOLOIST_DATA_DIR)


async def _soloist_ctl(command: str) -> int:
    """Send a command to the running Soloist. The exit code is 0 only if it is logged in."""
    result = await _exec(lambda: subprocess.run(
        [SOLOIST_BIN, "ctl", command, "--data-dir", SOLOIST_DATA_DIR],
        capture_output=True, timeout=10,
    ), timeout=12)
    return result.returncode


async def _spotify_reachable() -> bool:
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection("api.spotify.com", 443), timeout=5)
    except OSError:
        return False
    writer.close()
    return True


class Plugin:
    _process: subprocess.Popen | None = None
    _engine_task: asyncio.Task | None = None
    _engine_state: str = "off"  # off | starting | offline | installing | pairing | ready | refused | failed
    _engine_error: str | None = None
    _api_poll_task: asyncio.Task | None = None
    _settings: dict = {}
    _last_event: dict | None = None
    _polled_at: float = 0
    # Dashboard server
    _dashboard_server: asyncio.Server | None = None
    _track_meta: dict | None = None
    # OAuth / Spotify API state
    _setup_server: asyncio.Server | None = None
    _pkce_verifier: str | None = None
    _oauth_redirect_uri: str | None = None
    _access_token: str | None = None
    _refresh_token: str | None = None
    _token_expires_at: float = 0
    _token_retry_at: float = 0
    _user_id: str | None = None
    _setup_task: asyncio.Task | None = None
    _pairing_task: asyncio.Task | None = None
    _login_token: str | None = None  # signs librespot in until it has stored its own login
    # Playback poll state
    _poll_play_state: str | None = None   # "playing" | "paused" | None
    _poll_track_id: str | None = None
    _poll_volume: int | None = None
    _active_device: dict | None = None  # {id, name, type}
    # Token refresh lock (initialized in _main)
    _token_refresh_lock: asyncio.Lock | None = None
    _pa_volume_boosted: bool = False

    # ── Lifecycle ──────────────────────────────────────────────

    async def _main(self):
        self._token_refresh_lock = asyncio.Lock()
        self._settings = _load_settings()
        # Restore persisted tokens
        self._access_token = self._settings.get("access_token")
        self._refresh_token = self._settings.get("refresh_token")
        self._token_expires_at = self._settings.get("token_expires_at", 0)
        safe_keys = {k: v for k, v in self._settings.items()
                     if k not in ("access_token", "refresh_token", "token_expires_at", "spotify_client_id")}
        decky.logger.info("Deckify loaded, settings: %s", safe_keys)
        await self._start_dashboard()
        if self._access_token:
            self._start_api_poll()
        await self.start_engine()

    async def _unload(self):
        decky.logger.info("Deckify unloading")
        if self._setup_task:
            self._setup_task.cancel()
        self._cancel_pairing()
        await self.stop_engine()
        await self._stop_dashboard()
        await self._stop_setup_server()
        await self._stop_api_poll()

    async def _uninstall(self):
        await self._unload()

    async def _migration(self):
        decky.logger.info("Deckify migrating")
        decky.migrate_logs(
            os.path.join(decky.DECKY_USER_HOME, ".config", "deckify", "deckify.log")
        )
        decky.migrate_settings(
            os.path.join(decky.DECKY_HOME, "settings", "deckify.json"),
            os.path.join(decky.DECKY_USER_HOME, ".config", "deckify"),
        )
        decky.migrate_runtime(
            os.path.join(decky.DECKY_HOME, "deckify"),
            os.path.join(decky.DECKY_USER_HOME, ".local", "share", "deckify"),
        )

    # ── Callable methods (frontend → backend) ─────────────────

    async def start_engine(self) -> dict:
        if self._engine_task is None or self._engine_task.done():
            await self._set_engine_state("starting")
            self._engine_task = asyncio.create_task(self._run_engine())
        return {"ok": True}

    async def stop_engine(self) -> dict:
        task, self._engine_task = self._engine_task, None
        if task:
            task.cancel()
        # Signal the engine before waiting for anything: when Decky 4 unloads a plugin,
        # its event loop hangs at the first real await until the plugin is killed.
        await self._kill_engine()
        if task:
            await asyncio.gather(task, return_exceptions=True)
        await self._set_engine_state("off")
        return {"ok": True}

    async def use_engine(self, engine: str) -> dict:
        if engine not in ENGINE_NAMES:
            return {"ok": False, "error": f"Unknown engine: {engine}"}
        if engine == "soloist" and not _soloist_ready():
            return {"ok": False, "error": "Set up Soloist first"}
        await self.cancel_setup()
        await self.stop_engine()
        self._settings["engine"] = engine
        _save_settings(self._settings)
        return await self.start_engine()

    async def get_status(self) -> dict:
        return {
            "engine": self._engine_status(),
            "settings": {k: v for k, v in self._settings.items()
                         if k in ("device_name", "bitrate")},
            "track": self._track_meta,
            "volume": self._poll_volume,
            "is_playing": self._poll_play_state == "playing",
            "position_ms": self._position_ms(),
        }

    async def get_settings(self) -> dict:
        return dict(self._settings)

    async def set_setting(self, key: str, value) -> dict:
        if key not in DEFAULT_SETTINGS:
            return {"ok": False, "error": f"unknown setting: {key}"}
        if key == "device_name":
            if not isinstance(value, str) or any(ord(char) < 32 or ord(char) == 127 for char in value):
                return {"ok": False, "error": "Device name must be text without control characters"}
            value = value.strip()
            self._settings["device_name_customized"] = True
        self._settings[key] = value
        _save_settings(self._settings)
        decky.logger.info("Setting updated: %s = %s", key, value)
        return {"ok": True, "settings": dict(self._settings)}

    # ── Playback control callable methods ────────────────────────

    async def control_playback(self, action: str, device_id: str = "") -> dict:
        decky.logger.info("control_playback: action=%s device_id=%s", action, device_id)
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}

        action_map = {
            "play": ("PUT", "me/player/play"),
            "pause": ("PUT", "me/player/pause"),
            "next": ("POST", "me/player/next"),
            "previous": ("POST", "me/player/previous"),
        }
        if action not in action_map:
            return {"ok": False, "error": f"Unknown action: {action}"}

        method, endpoint = action_map[action]
        params = {"device_id": device_id} if device_id else None
        try:
            await _exec(_spotify_api_request, endpoint, token, method, params)
            await self._poll_after_command()
            return {"ok": True}
        except urllib.error.HTTPError as e:
            if e.code == 404 and action == "play":
                return await self._transfer_and_play(token, device_id)
            if e.code == 404:
                return {"ok": False, "error": "Nothing is playing"}
            return {"ok": False, "error": _parse_spotify_error(e)}
        except Exception as e:
            decky.logger.error("control_playback(%s) failed: %s", action, e)
            return {"ok": False, "error": str(e)}

    async def _transfer_and_play(self, token: str, device_id: str) -> dict:
        try:
            device_id = device_id or await self._find_device(token)
            if not device_id:
                return self._no_device_error()
            decky.logger.info("No active device, playing on %s", device_id)
            await _exec(
                _spotify_api_request, "me/player", token, "PUT", None,
                {"device_ids": [device_id], "play": True},
            )
            await self._poll_after_command()
            return {"ok": True}
        except Exception as e:
            decky.logger.error("Starting playback on a new device failed: %s", e)
            return self._no_device_error()

    async def _find_device(self, token: str) -> str | None:
        """Pick where to play while nothing is active: here if possible, else on any other device."""
        for attempt in range(6):
            devices = (await _exec(_spotify_api_request, "me/player/devices", token))["devices"]
            here = next((device for device in devices if device["name"] == self._device_name()), None)
            if here:
                return here["id"]
            # After a restart Spotify only lists Soloist once it has been activated
            if attempt == 0 and (self._engine != "soloist" or await _soloist_ctl("activate") != 0):
                break
            await asyncio.sleep(0.5)
        return devices[0]["id"] if devices else None

    def _no_device_error(self) -> dict:
        way_out = f"Open Spotify on your phone, tap the devices button and choose {self._device_name()}."
        if self._engine == "librespot" and self._engine_state == "pairing":
            way_out = "Choose Connect this device in the Deckify panel."
        return {"ok": False, "error": f"No device to play on. {way_out}"}

    async def set_volume(self, volume_percent: int) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}

        volume_percent = max(0, min(100, int(volume_percent)))
        try:
            await _exec(
                _spotify_api_request, "me/player/volume", token, "PUT",
                {"volume_percent": volume_percent},
            )
            await self._update_volume(volume_percent)
            return {"ok": True}
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {"ok": False, "error": "Nothing is playing"}
            return {"ok": False, "error": _parse_spotify_error(e)}
        except Exception as e:
            decky.logger.error("set_volume(%d) failed: %s", volume_percent, e)
            return {"ok": False, "error": str(e)}

    # ── Playlist / context-play callable methods ─────────────────

    async def get_playlists(self, offset: int = 0) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        try:
            data = await _exec(_spotify_api_request, "me/playlists", token, "GET", {"limit": 50, "offset": offset})
            playlists = []
            for p in data["items"]:
                images = p.get("images") or []
                playlists.append({
                    "id": p["id"],
                    "name": p.get("name", ""),
                    "image_url": _image_url(images),
                    "track_count": (p.get("items") or p.get("tracks") or {}).get("total", 0),
                    "uri": p.get("uri", ""),
                })
            return {"ok": True, "items": playlists, "total": data["total"], "next": _next_offset(data)}
        except Exception as e:
            decky.logger.error("get_playlists failed: %s", e)
            return {"ok": False, "error": _parse_spotify_error(e)}

    async def get_playlist_tracks(self, playlist_id: str, offset: int = 0) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        try:
            data = await _exec(
                _spotify_api_request,
                f"playlists/{playlist_id}/items", token, "GET",
                {"limit": 50, "offset": offset},
            )
            entries = [item.get("item") or item.get("track") for item in data["items"]]
            tracks = [_track_item(t, f"spotify:playlist:{playlist_id}") for t in entries if t]
            return {"ok": True, "items": tracks, "total": data["total"], "next": _next_offset(data)}
        except Exception as e:
            if isinstance(e, urllib.error.HTTPError) and e.code in (403, 404):
                return {"ok": False, "error": "Spotify does not share the songs of this playlist. You can still play it."}
            decky.logger.error("get_playlist_tracks failed: %s", e)
            return {"ok": False, "error": _parse_spotify_error(e)}

    async def get_liked_tracks(self, offset: int = 0) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        try:
            data = await _exec(
                _spotify_api_request, "me/tracks", token, "GET",
                {"limit": 50, "offset": offset},
            )
            if self._user_id is None:
                self._user_id = (await _exec(_spotify_api_request, "me", token))["id"]
            collection = f"spotify:user:{urllib.parse.quote(self._user_id, safe='')}:collection"
            tracks = [_track_item(item["track"], collection) for item in data["items"] if item.get("track")]
            return {"ok": True, "items": tracks, "total": data["total"], "next": _next_offset(data)}
        except Exception as e:
            decky.logger.error("get_liked_tracks failed: %s", e)
            return {"ok": False, "error": _parse_spotify_error(e)}

    async def get_saved_episodes(self, offset: int = 0) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        try:
            data = await _exec(
                _spotify_api_request, "me/episodes", token, "GET",
                {"limit": 50, "offset": offset},
            )
            episodes = []
            for item in data["items"]:
                ep = item.get("episode")
                if ep is None:
                    continue
                images = ep.get("images") or []
                episodes.append({
                    "id": ep.get("id"),
                    "name": ep.get("name", ""),
                    "artist": ep.get("show", {}).get("name", ""),
                    "uri": ep.get("uri", ""),
                    "context_uri": ep.get("show", {}).get("uri", ""),
                    "duration_ms": ep.get("duration_ms", 0),
                    "image_url": _image_url(images),
                })
            return {"ok": True, "items": episodes, "total": data["total"], "next": _next_offset(data)}
        except Exception as e:
            decky.logger.error("get_saved_episodes failed: %s", e)
            return {"ok": False, "error": _parse_spotify_error(e)}

    async def get_saved_albums(self, offset: int = 0) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        try:
            data = await _exec(
                _spotify_api_request, "me/albums", token, "GET",
                {"limit": 50, "offset": offset},
            )
            albums = []
            for item in data["items"]:
                a = item.get("album")
                if a is None:
                    continue
                images = a.get("images") or []
                artists = ", ".join(ar["name"] for ar in a.get("artists", []))
                albums.append({
                    "id": a["id"],
                    "name": a.get("name", ""),
                    "artist": artists,
                    "image_url": _image_url(images),
                    "track_count": a.get("total_tracks", 0),
                    "uri": a.get("uri", ""),
                })
            return {"ok": True, "items": albums, "total": data["total"], "next": _next_offset(data)}
        except Exception as e:
            decky.logger.error("get_saved_albums failed: %s", e)
            return {"ok": False, "error": _parse_spotify_error(e)}

    async def get_album_tracks(self, album_id: str, offset: int = 0) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        try:
            data = await _exec(
                _spotify_api_request,
                f"albums/{album_id}/tracks", token, "GET",
                {"limit": 50, "offset": offset},
            )
            tracks = [_track_item(t, f"spotify:album:{album_id}") for t in data["items"]]
            return {"ok": True, "items": tracks, "total": data["total"], "next": _next_offset(data)}
        except Exception as e:
            decky.logger.error("get_album_tracks failed: %s", e)
            return {"ok": False, "error": _parse_spotify_error(e)}

    async def get_followed_artists(self, after: str | None = None) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        try:
            cursor = {"after": after} if after else {}
            data = await _exec(
                _spotify_api_request, "me/following", token, "GET",
                {"type": "artist", "limit": 50, **cursor},
            )
            page = data["artists"]
            artists = []
            for a in page["items"]:
                images = a.get("images") or []
                artists.append({
                    "id": a["id"],
                    "name": a.get("name", ""),
                    "image_url": _image_url(images),
                })
            return {"ok": True, "items": artists, "total": page["total"], "next": page["cursors"]["after"]}
        except Exception as e:
            decky.logger.error("get_followed_artists failed: %s", e)
            return {"ok": False, "error": _parse_spotify_error(e)}

    async def get_artist_albums(self, artist_id: str, offset: int = 0) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        try:
            data = await _exec(
                _spotify_api_request,
                f"artists/{artist_id}/albums", token, "GET",
                {"limit": 10, "offset": offset, "include_groups": "album,single"},
            )
            albums = []
            for a in data["items"]:
                images = a.get("images") or []
                ar = ", ".join(x["name"] for x in a.get("artists", []))
                albums.append({
                    "id": a["id"],
                    "name": a.get("name", ""),
                    "artist": ar,
                    "image_url": _image_url(images),
                    "track_count": a.get("total_tracks", 0),
                    "uri": a.get("uri", ""),
                })
            return {"ok": True, "items": albums, "total": data["total"], "next": _next_offset(data)}
        except Exception as e:
            decky.logger.error("get_artist_albums failed: %s", e)
            return {"ok": False, "error": _parse_spotify_error(e)}

    async def search_spotify(self, query: str, types: str = "track,artist,album,playlist", offset: int = 0) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        try:
            data = await _exec(
                _spotify_api_request, "search", token, "GET",
                {"q": query, "type": types, "limit": 10, "offset": offset},
            )
            if not data:
                return {"ok": True, "tracks": [], "artists": [], "albums": [], "playlists": []}
            tracks = [_track_item(t, t["album"]["uri"]) for t in data.get("tracks", {}).get("items", [])]
            artists_out = []
            for a in data.get("artists", {}).get("items", []):
                images = a.get("images") or []
                artists_out.append({
                    "id": a["id"], "name": a.get("name", ""),
                    "image_url": _image_url(images),
                })
            albums_out = []
            for a in data.get("albums", {}).get("items", []):
                images = a.get("images") or []
                ar = ", ".join(x["name"] for x in a.get("artists", []))
                albums_out.append({
                    "id": a["id"], "name": a.get("name", ""), "artist": ar,
                    "image_url": _image_url(images),
                    "track_count": a.get("total_tracks", 0), "uri": a.get("uri", ""),
                })
            playlists_out = []
            for p in data.get("playlists", {}).get("items", []):
                if p is None:
                    continue
                images = p.get("images") or []
                playlists_out.append({
                    "id": p["id"], "name": p.get("name", ""),
                    "image_url": _image_url(images),
                    "track_count": (p.get("items") or p.get("tracks") or {}).get("total", 0),
                    "uri": p.get("uri", ""),
                })
            return {"ok": True, "tracks": tracks, "artists": artists_out, "albums": albums_out, "playlists": playlists_out}
        except Exception as e:
            decky.logger.error("search_spotify failed: %s", e)
            return {"ok": False, "error": _parse_spotify_error(e)}

    async def play_context(self, context_uri: str, offset_uri: str | None = None) -> dict:
        """Play an album, playlist, show or collection, optionally starting at one of its items."""
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        body = {"context_uri": context_uri}
        if offset_uri:
            body["offset"] = {"uri": offset_uri}

        def start(params=None):
            return _exec(_spotify_api_request, "me/player/play", token, "PUT", params, body)

        try:
            try:
                await start()
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                device_id = await self._find_device(token)
                if not device_id:
                    return self._no_device_error()
                await start({"device_id": device_id})
            await self._poll_after_command()
            return {"ok": True}
        except urllib.error.HTTPError as e:
            return {"ok": False, "error": _parse_spotify_error(e)}
        except Exception as e:
            decky.logger.error("play_context failed: %s", e)
            return {"ok": False, "error": str(e)}

    # ── Device callable methods ─────────────────────────────────

    async def get_devices(self) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        try:
            data = await _exec(_spotify_api_request, "me/player/devices", token)
            devices = data.get("devices", []) if data else []
            return {"ok": True, "devices": devices}
        except Exception as e:
            decky.logger.error("get_devices failed: %s", e)
            return {"ok": False, "error": _parse_spotify_error(e)}

    async def transfer_playback(self, device_id: str) -> dict:
        token = await self._ensure_token()
        if not token:
            return {"ok": False, "error": "Not authenticated"}
        try:
            await _exec(
                _spotify_api_request, "me/player", token, "PUT", None,
                {"device_ids": [device_id]},
            )
            return {"ok": True}
        except urllib.error.HTTPError as e:
            return {"ok": False, "error": _parse_spotify_error(e)}
        except Exception as e:
            decky.logger.error("transfer_playback failed: %s", e)
            return {"ok": False, "error": str(e)}

    # ── OAuth callable methods ─────────────────────────────────

    async def start_oauth(self) -> dict:
        return await self._start_setup_server("")

    async def start_soloist_setup(self) -> dict:
        return await self._start_setup_server("/soloist")

    async def start_pairing(self) -> dict:
        """Return the address where the user allows librespot to play on their account.

        Choosing this device in the Spotify app does the same, but only if the app finds it on the network.
        """
        self._cancel_pairing()
        try:
            request = await _exec(
                _spotify_token_request, {"client_id": LIBRESPOT_CLIENT_ID, "scope": "streaming"}, SPOTIFY_DEVICE_CODE_URL,
            )
        except Exception as e:
            decky.logger.error("Pairing did not start: %s", e)
            return {"ok": False, "error": f"Spotify did not answer: {e}"}
        self._pairing_task = asyncio.create_task(self._pair(request))
        return {"ok": True, "landing_url": request["verification_uri_complete"]}

    async def _pair(self, request: dict):
        """Sign librespot in once the user has allowed it."""
        token = await self._wait_for_approval(request)
        if token:
            decky.logger.info("Pairing approved")
            await self.stop_engine()
            self._login_token = token
            await self.start_engine()
        await decky.emit("pairing_ended")

    async def _wait_for_approval(self, request: dict) -> str | None:
        """Keep asking at the pace Spotify demands. None means declined, expired or no longer needed."""
        interval, expires_at = request.get("interval", 5), time.time() + request["expires_in"]
        while time.time() < expires_at and self._engine_state != "ready":
            await asyncio.sleep(interval)
            try:
                answer = await _exec(_spotify_token_request, {
                    "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                    "client_id": LIBRESPOT_CLIENT_ID,
                    "device_code": request["device_code"],
                })
                return answer["access_token"]
            except urllib.error.HTTPError as e:
                error = e.read()
                if b"access_denied" in error:
                    break
                if b"slow_down" in error:
                    interval += 5
            except OSError as e:
                decky.logger.warning("Asking for the approval failed: %s", e)
        return None

    def _cancel_pairing(self):
        self._login_token = None
        if self._pairing_task:
            self._pairing_task.cancel()

    async def cancel_setup(self) -> dict:
        self._cancel_pairing()
        await self._stop_setup_server()
        return {"ok": True}

    async def _start_setup_server(self, path: str) -> dict:
        """Serve the phone pages on the local network and return the address to scan."""
        await self.cancel_setup()

        ssl_ctx, ssl_err = _ensure_ssl_cert()
        if not ssl_ctx:
            return {"ok": False, "error": f"Failed to create SSL certificate: {ssl_err}"}

        base_url = f"https://{_get_mdns_host()}:{OAUTH_SERVER_PORT}"
        self._oauth_redirect_uri = f"{base_url}/callback"

        try:
            self._setup_server = await asyncio.start_server(
                self._handle_setup_request, "0.0.0.0", OAUTH_SERVER_PORT,
                ssl=ssl_ctx,
            )
        except OSError as e:
            return {"ok": False, "error": f"Cannot start setup server: {e}"}

        decky.logger.info("Setup server started, landing URL: %s%s", base_url, path)
        return {"ok": True, "landing_url": f"{base_url}{path}"}

    async def _setup_soloist(self, api_key: str):
        """Install Soloist, store the key and switch over. Runs after the phone page is answered."""
        await self.stop_engine()
        await self._set_engine_state("installing")
        try:
            await _exec(_install_soloist, timeout=300)
            await _exec(_save_soloist_key, api_key, timeout=20)
        except Exception as e:
            await self._set_engine_state("failed", f"Could not set up Soloist: {e}")
            return
        self._settings["engine"] = "soloist"
        _save_settings(self._settings)
        await self.start_engine()

    async def get_auth_status(self) -> dict:
        if self._access_token and self._refresh_token:
            saved_version = self._settings.get("scopes_version", 0)
            needs_reauth = saved_version < CURRENT_SCOPES_VERSION
            return {"authenticated": True, "needs_reauth": needs_reauth}
        return {"authenticated": False, "needs_reauth": False}

    async def logout_spotify(self) -> dict:
        await self._stop_api_poll()
        self._access_token = None
        self._refresh_token = None
        self._token_expires_at = 0
        self._user_id = None
        self._poll_play_state = None
        self._poll_track_id = None
        self._poll_volume = None
        self._track_meta = None
        self._last_event = None
        self._active_device = None
        self._settings["spotify_client_id"] = ""
        for key in ("access_token", "refresh_token", "token_expires_at"):
            self._settings.pop(key, None)
        _save_settings(self._settings)
        decky.logger.info("Spotify logged out, tokens and client_id cleared")
        return {"ok": True}

    async def get_dashboard_url(self) -> dict:
        if self._dashboard_server is None:
            return {"ok": False, "error": "Dashboard server is unavailable"}
        return {"ok": True, "url": f"http://127.0.0.1:{DASHBOARD_PORT}"}

    # ── Dashboard server ──────────────────────────────────────

    async def _start_dashboard(self):
        if self._dashboard_server:
            return
        try:
            self._dashboard_server = await asyncio.start_server(
                self._handle_dashboard_request, "127.0.0.1", DASHBOARD_PORT,
            )
            decky.logger.info("Dashboard server started on port %d", DASHBOARD_PORT)
        except Exception as e:
            decky.logger.error("Failed to start dashboard server: %s", e)

    async def _stop_dashboard(self):
        if self._dashboard_server:
            self._dashboard_server.close()
            await self._dashboard_server.wait_closed()
            self._dashboard_server = None
            decky.logger.info("Dashboard server stopped")

    async def _handle_dashboard_request(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            method, target, body = await _read_request(reader)
            path = target.path
            qs = urllib.parse.parse_qs(target.query)

            # CORS preflight
            if method == "OPTIONS":
                header = "HTTP/1.1 204 No Content\r\nAccess-Control-Allow-Origin: *\r\nAccess-Control-Allow-Methods: GET, POST, OPTIONS\r\nAccess-Control-Allow-Headers: Content-Type\r\nConnection: close\r\n\r\n"
                writer.write(header.encode())
                await writer.drain()
                writer.close()
                return

            # API routes
            if path == "/api/status":
                await self._api_status(writer)
            elif path == "/api/image" and method == "GET":
                await self._serve_image(writer, qs.get("url", [""])[0])
            elif path == "/api/control" and method == "POST":
                action = qs.get("action", [None])[0]
                if not action:
                    await self._send_json(writer, 400, {"error": "Missing action param"})
                else:
                    result = await self.control_playback(action)
                    await self._send_json(writer, 200, result)
            elif path == "/api/volume" and method == "POST":
                value = qs.get("value", [None])[0]
                if value is None:
                    await self._send_json(writer, 400, {"error": "Missing value param"})
                else:
                    result = await self.set_volume(int(value))
                    await self._send_json(writer, 200, result)
            elif path == "/api/playlists" and method == "GET":
                offset = int(qs.get("offset", [0])[0])
                result = await self.get_playlists(offset)
                await self._send_json(writer, 200, result)
            elif path.startswith("/api/playlists/") and path.endswith("/tracks") and method == "GET":
                playlist_id = path.split("/")[3]
                offset = int(qs.get("offset", [0])[0])
                result = await self.get_playlist_tracks(playlist_id, offset)
                await self._send_json(writer, 200, result)
            elif path == "/api/liked-tracks" and method == "GET":
                offset = int(qs.get("offset", [0])[0])
                result = await self.get_liked_tracks(offset)
                await self._send_json(writer, 200, result)
            elif path == "/api/episodes" and method == "GET":
                offset = int(qs.get("offset", [0])[0])
                result = await self.get_saved_episodes(offset)
                await self._send_json(writer, 200, result)
            elif path == "/api/albums" and method == "GET":
                offset = int(qs.get("offset", [0])[0])
                result = await self.get_saved_albums(offset)
                await self._send_json(writer, 200, result)
            elif path.startswith("/api/albums/") and path.endswith("/tracks") and method == "GET":
                album_id = path.split("/")[3]
                offset = int(qs.get("offset", [0])[0])
                result = await self.get_album_tracks(album_id, offset)
                await self._send_json(writer, 200, result)
            elif path == "/api/artists" and method == "GET":
                result = await self.get_followed_artists(qs.get("offset", [None])[0])
                await self._send_json(writer, 200, result)
            elif path.startswith("/api/artists/") and path.endswith("/albums") and method == "GET":
                artist_id = path.split("/")[3]
                offset = int(qs.get("offset", [0])[0])
                result = await self.get_artist_albums(artist_id, offset)
                await self._send_json(writer, 200, result)
            elif path == "/api/search" and method == "GET":
                q = qs.get("q", [""])[0]
                if not q:
                    await self._send_json(writer, 400, {"error": "Missing q param"})
                else:
                    offset = int(qs.get("offset", [0])[0])
                    result = await self.search_spotify(q, offset=offset)
                    await self._send_json(writer, 200, result)
            elif path == "/api/play" and method == "POST":
                request = json.loads(body)
                result = await self.play_context(request["context_uri"], request.get("offset_uri"))
                await self._send_json(writer, 200, result)
            # Static files
            elif path == "/" or path == "/index.html":
                await self._serve_static(writer, "index.html")
            elif path.startswith("/assets/"):
                await self._serve_static(writer, path.lstrip("/"))
            else:
                # SPA fallback: serve index.html for non-API, non-asset paths
                await self._serve_static(writer, "index.html")
        except (asyncio.TimeoutError, asyncio.IncompleteReadError):
            writer.close()
        except Exception as e:
            decky.logger.error("Dashboard request error: %s", e)
            try:
                await self._send_json(writer, 500, {"error": str(e)})
            except Exception:
                pass

    async def _serve_image(self, writer: asyncio.StreamWriter, url: str):
        try:
            content_type, body = await _exec(_fetch_spotify_image, url)
        except ValueError as error:
            await self._send_json(writer, 400, {"error": str(error)})
            return
        except Exception as error:
            decky.logger.warning("Cover image download failed: %s", error)
            await self._send_json(writer, 502, {"error": "Cover image is unavailable"})
            return
        header = (
            "HTTP/1.1 200 OK\r\n"
            f"Content-Type: {content_type}\r\nContent-Length: {len(body)}\r\n"
            "Cache-Control: public, max-age=86400\r\n"
            "Connection: close\r\n\r\n"
        )
        writer.write(header.encode() + body)
        await writer.drain()
        writer.close()

    async def _api_status(self, writer: asyncio.StreamWriter):
        await self._send_json(writer, 200, {
            "authenticated": self._access_token is not None,
            "engine": self._engine_status(),
            "track": self._track_meta,
            "position_ms": self._position_ms(),
            "is_playing": self._poll_play_state == "playing",
            "volume": self._poll_volume,
        })

    async def _send_json(self, writer: asyncio.StreamWriter, status: int, data: dict):
        reason = {200: "OK", 204: "No Content", 400: "Bad Request", 404: "Not Found", 500: "Internal Server Error", 502: "Bad Gateway"}.get(status, "OK")
        body = json.dumps(data).encode()
        header = f"HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nAccess-Control-Allow-Origin: *\r\nConnection: close\r\n\r\n"
        writer.write(header.encode() + body)
        await writer.drain()
        writer.close()

    async def _serve_static(self, writer: asyncio.StreamWriter, rel_path: str):
        file_path = os.path.join(DASHBOARD_DIR, rel_path)
        # Path traversal check
        if not os.path.abspath(file_path).startswith(os.path.abspath(DASHBOARD_DIR)):
            await self._send_json(writer, 403, {"error": "Forbidden"})
            return
        if not os.path.isfile(file_path):
            await self._send_json(writer, 404, {"error": "Not found"})
            return

        mime_map = {
            ".html": "text/html; charset=utf-8",
            ".js": "application/javascript",
            ".css": "text/css",
            ".svg": "image/svg+xml",
            ".png": "image/png",
            ".ico": "image/x-icon",
            ".json": "application/json",
            ".woff2": "font/woff2",
        }
        ext = os.path.splitext(file_path)[1]
        content_type = mime_map.get(ext, "application/octet-stream")

        loop = asyncio.get_event_loop()
        body = await loop.run_in_executor(None, self._read_file, file_path)
        cache = "Cache-Control: public, max-age=31536000, immutable\r\n" if rel_path.startswith("assets/") else ""
        header = f"HTTP/1.1 200 OK\r\nContent-Type: {content_type}\r\nContent-Length: {len(body)}\r\n{cache}Connection: close\r\n\r\n"
        writer.write(header.encode() + body)
        await writer.drain()
        writer.close()

    @staticmethod
    def _read_file(path: str) -> bytes:
        with open(path, "rb") as f:
            return f.read()

    # ── Internal helpers ───────────────────────────────────────

    @property
    def _engine(self) -> str:
        return self._settings.get("engine", "librespot")

    def _device_name(self) -> str:
        return self._settings.get("device_name") or socket.gethostname()

    def _engine_status(self) -> dict:
        return {
            "engine": self._engine,
            "state": self._engine_state,
            "error": self._engine_error,
            "device_name": self._device_name(),
            "soloist_ready": _soloist_ready(),
        }

    async def _set_engine_state(self, state: str, error: str | None = None):
        if (state, error) == (self._engine_state, self._engine_error):
            return
        self._engine_state, self._engine_error = state, error
        decky.logger.info("Engine %s: %s%s", self._engine, state, f" ({error})" if error else "")
        await decky.emit("engine_status", self._engine_status())

    async def _run_engine(self):
        """Keep the selected engine running until it is stopped, refused or keeps failing."""
        failures = 0
        try:
            while True:
                await self._wait_for_network()
                started = time.monotonic()
                self._spawn_engine()
                exit_code = await self._watch_engine()
                if exit_code is None:
                    decky.logger.info("System woke up, restarting %s", self._engine)
                    await self._kill_engine()
                    await self._set_engine_state("starting")
                    continue
                self._clear_pid()
                decky.logger.error("%s exited with code %s", self._engine, exit_code)
                failures = failures + 1 if time.monotonic() - started < ENGINE_STABLE_SECONDS else 1
                if failures > ENGINE_MAX_RESTARTS:
                    raise RuntimeError(f"{ENGINE_NAMES[self._engine]} keeps stopping (code {exit_code})")
                if exit_code == SOLOIST_EXPIRED and self._engine == "soloist":
                    await self._set_engine_state("installing")
                    await _exec(_install_soloist, timeout=300)
                if self._engine == "librespot" and b"Login failed with reason: Bad credentials" in _engine_log_tail():
                    self._forget_login()
                await self._set_engine_state("starting")
                await asyncio.sleep(min(2 ** failures, 30))
        except AudioRefused:
            await self._kill_engine()
            await self._set_engine_state("refused")
        except Exception as e:
            await self._kill_engine()
            await self._set_engine_state("failed", str(e))

    async def _wait_for_network(self):
        """Both engines give up when started offline, so hold them back until Spotify answers."""
        while not await _spotify_reachable():
            await self._set_engine_state("offline")
            await asyncio.sleep(5)

    def _spawn_engine(self):
        self._kill_stale_engine()
        os.makedirs(CACHE_DIR, exist_ok=True)
        cmd = _engine_command(self._engine, self._device_name(), self._settings.get("bitrate", 320))
        decky.logger.info("Starting %s", " ".join(cmd))
        env = {**os.environ, "PULSE_SERVER": PULSE_SERVER, "XDG_RUNTIME_DIR": USER_RUNTIME_DIR}
        if self._login_token:  # not as an argument, those are visible to every process
            env["LIBRESPOT_ACCESS_TOKEN"] = self._login_token
        with open(ENGINE_LOG_FILE, "wb") as log:
            self._process = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT)
        self._pa_volume_boosted = False
        self._write_pid(self._process.pid)

    async def _watch_engine(self) -> int | None:
        """Return the engine's exit code, or None once the system slept and woke up."""
        while self._process.poll() is None:
            await self._check_engine()
            before = time.time()
            await asyncio.sleep(ENGINE_TICK_SECONDS)
            if time.time() - before > SUSPEND_GAP_SECONDS:
                return None
        return self._process.returncode

    async def _check_engine(self):
        if self._engine == "soloist":
            code = 0 if self._engine_state == "ready" else await _soloist_ctl("now")
            if code == SOLOIST_CTL_UNREACHABLE:
                return
            paired = code == 0
        else:
            if _audio_refused():
                raise AudioRefused
            paired = os.path.isfile(LIBRESPOT_CREDENTIALS)
            if self._login_token and not paired:
                return  # still signing in
            self._login_token = None
            if not self._pa_volume_boosted:
                await self._boost_pa_volume()
        await self._set_engine_state("ready" if paired else "pairing")

    def _forget_login(self):
        """Drop a login that Spotify no longer accepts, so that this device can be connected again."""
        decky.logger.warning("Spotify refused librespot's login")
        self._login_token = None
        if os.path.isfile(LIBRESPOT_CREDENTIALS):
            os.remove(LIBRESPOT_CREDENTIALS)

    async def _kill_engine(self):
        proc, self._process = self._process, None
        if proc is None:
            return
        if proc.poll() is None:
            decky.logger.info("Stopping %s pid=%d", self._engine, proc.pid)
            proc.terminate()
            try:
                await _exec(lambda: proc.wait(timeout=5))
            except subprocess.TimeoutExpired:
                decky.logger.warning("%s did not exit, killing it", self._engine)
                proc.kill()
                await _exec(proc.wait)
        self._clear_pid()

    def _kill_stale_engine(self):
        """Stop an engine orphaned by a previous plugin instance."""
        try:
            with open(ENGINE_PID_FILE) as f:
                pid = int(f.read())
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                binary = os.fsdecode(f.read().split(b"\0")[0])
            if binary in (LIBRESPOT_BIN, SOLOIST_BIN):
                decky.logger.info("Stopping stale engine pid=%d", pid)
                os.kill(pid, signal.SIGTERM)
        except (OSError, ValueError):
            pass
        self._clear_pid()

    @staticmethod
    def _write_pid(pid: int):
        with open(ENGINE_PID_FILE, "w") as f:
            f.write(str(pid))

    @staticmethod
    def _clear_pid():
        try:
            os.remove(ENGINE_PID_FILE)
        except FileNotFoundError:
            pass

    def _start_api_poll(self):
        if self._api_poll_task and not self._api_poll_task.done():
            return
        self._api_poll_task = asyncio.get_event_loop().create_task(
            self._poll_api_loop()
        )

    async def _stop_api_poll(self):
        task = self._api_poll_task
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._api_poll_task = None

    # ── OAuth / Spotify API helpers ──────────────────────────

    async def _handle_setup_request(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            method, target, body = await _read_request(reader)
            if target.path == "/callback":
                await self._handle_oauth_callback(target.query, writer)
            elif target.path == "/auth":
                await self._handle_auth_redirect(target.query, writer)
            elif target.path == "/soloist" and method == "POST":
                await self._handle_soloist_key(body.decode(), writer)
            elif target.path == "/soloist":
                await self._send_page(writer, 200, "Set up Soloist", SOLOIST_FORM)
            elif target.path == "/":
                await self._send_login_page(writer)
            else:
                await self._send_page(writer, 404, "Page not found", "<p>Scan the QR code on your Deck again.</p>")
        except (asyncio.TimeoutError, asyncio.IncompleteReadError):
            writer.close()  # browsers open spare connections without using them
        except Exception as e:
            decky.logger.error("Setup request error [%s]: %s", type(e).__name__, e)
            try:
                await self._send_page(writer, 500, "Something went wrong", f"<p>{escape(str(e))}</p>")
            except Exception:
                pass

    async def _send_login_page(self, writer: asyncio.StreamWriter):
        client_id = escape(self._settings.get("spotify_client_id", ""), quote=True)
        await self._send_page(writer, 200, "Connect Spotify", f"""
<form action="/auth">
<ol>
<li>Open the <a href="https://developer.spotify.com/dashboard" target="_blank">Spotify developer dashboard</a> and create an app. Check <strong>Web API</strong>.</li>
<li>Give the app this redirect URI: <code>{escape(self._oauth_redirect_uri)}</code></li>
<li><label for="client_id">Paste the app's Client ID here:</label>
<input id="client_id" name="client_id" value="{client_id}" required autocapitalize="off" autocomplete="off" spellcheck="false"></li>
</ol>
<button>Continue to Spotify</button>
</form>""")

    async def _handle_oauth_callback(self, query: str, writer: asyncio.StreamWriter):
        fields = urllib.parse.parse_qs(query)
        try:
            if "code" not in fields:
                raise RuntimeError(f"Spotify answered: {fields.get('error', ['no login code'])[0]}")
            client_id = self._settings.get("spotify_client_id", "").strip()
            token_data = await _exec(_spotify_token_request, {
                "grant_type": "authorization_code",
                "code": fields["code"][0],
                "redirect_uri": self._oauth_redirect_uri,
                "client_id": client_id,
                "code_verifier": self._pkce_verifier,
            })
        except Exception as e:
            decky.logger.error("OAuth callback error: %s", e)
            await self._send_page(
                writer, 400, "Spotify did not connect",
                f'<p class="error">{escape(str(e))}</p><p><a href="/">Try again</a></p>',
            )
            return

        self._access_token = token_data["access_token"]
        self._refresh_token = token_data.get("refresh_token")
        self._token_expires_at = time.time() + token_data.get("expires_in", 3600) - 60
        self._token_retry_at = 0
        self._settings["access_token"] = self._access_token
        self._settings["refresh_token"] = self._refresh_token
        self._settings["token_expires_at"] = self._token_expires_at
        self._settings["scopes_version"] = CURRENT_SCOPES_VERSION
        _save_settings(self._settings)
        self._start_api_poll()
        await decky.emit("oauth_complete", {"authenticated": True})
        decky.logger.info("OAuth complete, tokens saved")

        next_step = "<p>You can close this page and go back to your Deck.</p>"
        if self._engine_state == "pairing":
            next_step = await self._pairing_step()
        await self._send_page(writer, 200, "Spotify is connected", next_step)
        await self._stop_setup_server()

    async def _handle_soloist_key(self, form: str, writer: asyncio.StreamWriter):
        api_key = urllib.parse.parse_qs(form).get("api_key", [""])[0].strip()
        if not (0 < len(api_key) <= 4096 and api_key.isascii() and api_key.isprintable() and " " not in api_key):
            error = '<p class="error">That is not a Soloist API key. Copy it from Spotify again.</p>'
            await self._send_page(writer, 400, "Set up Soloist", error + SOLOIST_FORM)
            return
        self._setup_task = asyncio.create_task(self._setup_soloist(api_key))
        await self._send_page(writer, 200, "Key saved", f"""
<ol>
<li>Your Deck is now downloading Soloist from Spotify. This can take a minute.</li>
<li>{self._choose_in_spotify()}</li>
</ol>""")
        await self._stop_setup_server()

    async def _pairing_step(self) -> str:
        """Soloist can only be paired from the Spotify app. For librespot, an approval in the browser is enough."""
        pairing = {"ok": False} if self._engine == "soloist" else await self.start_pairing()
        if not pairing["ok"]:
            return f"<p>One step left. {self._choose_in_spotify()}</p>"
        return (
            "<p>One step left: allow your Deck to play music too.</p>"
            f'<p><a class="button" href="{escape(pairing["landing_url"])}">Connect your Deck</a></p>'
        )

    def _choose_in_spotify(self) -> str:
        return (
            "Open the Spotify app on the same Wi-Fi as your Deck, play something, tap the devices button "
            f"and choose <strong>{escape(self._device_name())}</strong>."
        )

    async def _handle_auth_redirect(self, query: str, writer: asyncio.StreamWriter):
        client_id = urllib.parse.parse_qs(query).get("client_id", [""])[0].strip()
        if not client_id:
            await self._send_login_page(writer)
            return
        self._settings["spotify_client_id"] = client_id
        _save_settings(self._settings)
        decky.logger.info("Client ID saved from web form")
        await self._redirect_to_spotify(client_id, writer)

    async def _redirect_to_spotify(self, client_id: str, writer: asyncio.StreamWriter):
        verifier, challenge = _generate_pkce_pair()
        self._pkce_verifier = verifier
        params = urllib.parse.urlencode({
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": self._oauth_redirect_uri,
            "scope": SPOTIFY_SCOPES,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
        })
        auth_url = f"{SPOTIFY_AUTH_URL}?{params}"
        header = f"HTTP/1.1 302 Found\r\nLocation: {auth_url}\r\nConnection: close\r\n\r\n"
        writer.write(header.encode("utf-8"))
        await writer.drain()
        writer.close()

    async def _send_html(self, writer: asyncio.StreamWriter, status: int, html: str):
        reason = {200: "OK", 400: "Bad Request", 404: "Not Found", 500: "Internal Server Error"}.get(status, "OK")
        encoded = html.encode("utf-8")
        header = (
            f"HTTP/1.1 {status} {reason}\r\n"
            f"Content-Type: text/html; charset=utf-8\r\n"
            f"Content-Length: {len(encoded)}\r\n"
            f"Connection: close\r\n\r\n"
        )
        writer.write(header.encode("utf-8") + encoded)
        await writer.drain()
        writer.close()

    async def _send_page(self, writer: asyncio.StreamWriter, status: int, title: str, body: str):
        await self._send_html(writer, status, _page(title, body))

    async def _stop_setup_server(self):
        server, self._setup_server = self._setup_server, None
        if server:
            server.close()
            await server.wait_closed()
            decky.logger.info("Setup server stopped")

    async def _ensure_token(self) -> str | None:
        if not self._access_token:
            return None
        if time.time() < self._token_expires_at:
            return self._access_token
        if not self._refresh_token:
            return None
        async with self._token_refresh_lock:
            # Double-check after acquiring lock — another coroutine may have refreshed
            if time.time() < self._token_expires_at:
                return self._access_token
            if not self._refresh_token or time.monotonic() < self._token_retry_at:
                return None
            try:
                client_id = self._settings.get("spotify_client_id", "").strip()
                token_data = await _exec(_spotify_token_request, {
                    "grant_type": "refresh_token",
                    "refresh_token": self._refresh_token,
                    "client_id": client_id,
                })
                self._access_token = token_data["access_token"]
                if "refresh_token" in token_data:
                    self._refresh_token = token_data["refresh_token"]
                self._token_expires_at = time.time() + token_data.get("expires_in", 3600) - 60
                self._settings["access_token"] = self._access_token
                self._settings["refresh_token"] = self._refresh_token
                self._settings["token_expires_at"] = self._token_expires_at
                _save_settings(self._settings)
                decky.logger.info("Token refreshed successfully")
                return self._access_token
            except urllib.error.HTTPError as e:
                self._token_retry_at = time.monotonic() + 30
                try:
                    error = json.loads(e.read()).get("error")
                except (ValueError, AttributeError, OSError):
                    error = None
                if e.code in (400, 401) and error in ("invalid_grant", "invalid_client"):
                    self._access_token = None
                    self._refresh_token = None
                    self._token_expires_at = 0
                    for key in ("access_token", "refresh_token", "token_expires_at"):
                        self._settings.pop(key, None)
                    _save_settings(self._settings)
                    decky.logger.warning("Spotify authorization expired (%s); reconnect required", error)
                    await decky.emit("auth_expired")
                else:
                    decky.logger.error("Token refresh failed: HTTP %s; retrying in 30s", e.code)
                return None
            except Exception as e:
                self._token_retry_at = time.monotonic() + 30
                decky.logger.error("Token refresh failed: %s", e)
                return None

    async def _poll_playback(self) -> bool:
        """Poll GET /me/player and emit events. Returns True if API call succeeded."""
        token = await self._ensure_token()
        if not token:
            return True  # not a network issue

        try:
            data = await _exec(_spotify_api_request, "me/player", token, "GET", {"additional_types": "episode"})
        except urllib.error.HTTPError as e:
            if e.code == 401:
                self._token_expires_at = 0  # force refresh on next call
                return True
            decky.logger.warning("Poll playback API error: %s", e.code)
            return True  # API reachable, not a network issue
        except Exception as e:
            decky.logger.warning("Poll playback failed: %s", e)
            return False

        # 204 No Content → no active playback
        if data is None:
            if self._poll_play_state is not None:
                self._poll_play_state = None
                self._poll_track_id = None
                event = {"event": "stopped"}
                self._last_event = event
                await decky.emit("playback_event", event)
            return True

        item = data.get("item")
        if item is None:
            return True

        is_playing = data.get("is_playing", False)
        progress_ms = data.get("progress_ms") or 0
        track_id = item.get("id", "")
        duration_ms = item.get("duration_ms", 0)

        if track_id != self._poll_track_id:
            self._poll_track_id = track_id
            if item.get("type") == "episode":
                show = item.get("show") or {}
                artist = show.get("name") or "Unknown"
                album_name = ""
                images = item.get("images") or show.get("images") or []
            else:
                album = item.get("album") or {}
                artist = ", ".join(a["name"] for a in item.get("artists", [])) or "Unknown"
                album_name = album.get("name", "")
                images = album.get("images") or []
            artwork_url = _image_url(images, width=640)
            meta = {
                "track_id": track_id,
                "name": item.get("name", "Unknown"),
                "artist": artist,
                "album": album_name,
                "artwork_url": artwork_url,
                "duration_ms": duration_ms,
            }
            self._track_meta = meta
            await decky.emit("track_metadata", meta)

        new_state = "playing" if is_playing else "paused"
        event = {
            "event": new_state,
            "track_id": track_id,
            "position_ms": progress_ms,
            "duration_ms": duration_ms,
        }
        self._last_event = event
        self._polled_at = time.monotonic()
        # Always emit while playing so the frontend re-anchors its position
        if is_playing or new_state != self._poll_play_state:
            await decky.emit("playback_event", event)
        self._poll_play_state = new_state

        device = data.get("device", {})
        if device.get("id"):
            new_device = {
                "id": device["id"],
                "name": device.get("name", "Unknown"),
                "type": device.get("type", "unknown"),
            }
            prev_id = self._active_device.get("id") if self._active_device else None
            self._active_device = new_device
            if device["id"] != prev_id:
                await decky.emit("device_changed", new_device)
        volume_percent = device.get("volume_percent")
        if volume_percent is not None:
            await self._update_volume(volume_percent)

        return True

    async def _update_volume(self, volume_percent: int):
        if volume_percent != self._poll_volume:
            self._poll_volume = volume_percent
            await decky.emit("playback_event", {"event": "volume_set", "volume": volume_percent})

    def _position_ms(self) -> int:
        """Position right now: the last poll is up to three seconds old."""
        event = self._last_event or {}
        position = event.get("position_ms", 0)
        if event.get("event") != "playing":
            return position
        return min(position + int((time.monotonic() - self._polled_at) * 1000), event["duration_ms"])

    async def _poll_after_command(self):
        """Learn what a command did now instead of at the next regular poll."""
        await asyncio.sleep(0.6)  # Spotify needs a moment to apply it
        await self._poll_playback()

    async def _boost_pa_volume(self):
        """Set librespot's PulseAudio sink-input to 150% for audible volume."""
        if not self._process:
            return
        pid = self._process.pid
        try:
            env = os.environ.copy()
            env["PULSE_SERVER"] = PULSE_SERVER

            def _list_sinks():
                return subprocess.run(
                    ["pactl", "list", "sink-inputs"],
                    capture_output=True, text=True, env=env,
                )

            result = await _exec(_list_sinks)
            sink_input_id = None
            current_id = None
            for line in result.stdout.splitlines():
                line = line.strip()
                if line.startswith("Sink Input #"):
                    current_id = line.split("#")[1]
                elif "application.process.id" in line and f'"{pid}"' in line:
                    sink_input_id = current_id
                    break
            if sink_input_id:

                def _set_vol():
                    return subprocess.run(
                        ["pactl", "set-sink-input-volume", sink_input_id, "150%"],
                        capture_output=True, text=True, env=env,
                    )

                await _exec(_set_vol)
                decky.logger.info("PA volume boosted to 150%% for sink-input %s", sink_input_id)
                self._pa_volume_boosted = True
        except Exception as e:
            decky.logger.warning("Failed to boost PA volume: %s", e)

    async def _poll_api_loop(self):
        """Poll Spotify Web API for playback state, independent of the engine."""
        try:
            while True:
                await self._poll_playback()
                await asyncio.sleep(3)
        except asyncio.CancelledError:
            pass
