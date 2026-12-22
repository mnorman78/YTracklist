"""YouTube Music sign-in (from a copied browser request) and playlist creation."""
import codecs
import json
import os
import re
from pathlib import Path

import requests
from ytmusicapi import YTMusic
from ytmusicapi.helpers import initialize_headers

AUTH_FILE = Path.home() / ".ytracklist" / "auth.json"
OLD_FOLDER = Path.home() / ".tracklist"  # used before the app was renamed
PRIVACY = ("PRIVATE", "UNLISTED", "PUBLIC")
CHUNK = 50
_WANTED = ("cookie", "x-goog-authuser", "x-goog-pageid", "user-agent")


class UserError(Exception):
    """A problem whose message is written for the person using the app."""


def parse_request(text):
    """Pull the sign-in headers out of a request copied from browser dev tools.

    Accepts "Copy as cURL", "Copy request headers", "Copy as fetch", and header
    names and values on alternating lines.
    """
    found = {}
    quoted = r"(\$?)'((?:[^'\\]|\\.|'\\'')*)'"
    if re.match(r"\s*curl\s", text):
        for dollar, value in re.findall(r"(?:-H|--header)\s+" + quoted, text):
            name, _, value = _unquote(dollar, value).partition(":")
            found[name.strip().lower()] = value.strip()
        for dollar, value in re.findall(r"(?:-b|--cookie)\s+" + quoted, text):
            found["cookie"] = _unquote(dollar, value)
    else:
        for name in _WANTED:
            m = re.search(rf'^[ \t]*"{name}"\s*:\s*("(?:[^"\\]|\\.)*")', text, re.I | re.M)
            if m:
                found[name] = json.loads(m.group(1))
                continue
            m = re.search(rf"^[ \t]*{name}[ \t]*(?::[ \t]*\n?|\n)[ \t]*(\S.*)$", text, re.I | re.M)
            if m:
                found[name] = m.group(1).strip()
    if "__Secure-3PAPISID=" not in found.get("cookie", ""):
        raise UserError(
            "That text doesn't include a signed-in YouTube Music request. Make sure you're signed in at "
            "music.youtube.com, filter the Network tab by “youtubei”, reload the page and copy one of the requests listed."
        )
    return {k: found[k] for k in _WANTED if found.get(k)}


def _unquote(dollar, value):
    if not dollar:
        return value.replace("'\\''", "'")
    return re.sub(r"\\(u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|.)", lambda m: codecs.decode(m.group(0), "unicode_escape"), value)


def _client(saved):
    headers = dict(initialize_headers())
    headers.update(saved)
    headers.setdefault("x-goog-authuser", "0")
    headers["authorization"] = "SAPISIDHASH pending"  # ytmusicapi signs each request itself
    return YTMusic(headers)


class Account:
    def __init__(self):
        self.client = None
        self.name = None

    def connect(self, text):
        saved = parse_request(text)
        self._sign_in(saved)
        AUTH_FILE.parent.mkdir(mode=0o700, exist_ok=True)
        AUTH_FILE.unlink(missing_ok=True)
        with os.fdopen(os.open(AUTH_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            json.dump(saved, f)

    def restore(self):
        """Sign in with the saved session, if there is one."""
        if OLD_FOLDER.is_dir() and not AUTH_FILE.parent.exists():
            OLD_FOLDER.rename(AUTH_FILE.parent)
        if self.client or not AUTH_FILE.exists():
            return
        self._sign_in(json.loads(AUTH_FILE.read_text()))

    def _sign_in(self, saved):
        try:
            client = _client(saved)
            name = client.get_account_info()["accountName"]
        except requests.RequestException as e:
            raise UserError("Couldn't reach YouTube Music. Check your connection and try again.") from e
        except Exception as e:
            raise UserError("YouTube Music didn't accept that sign-in. Copy a fresh request and connect again.") from e
        self.client, self.name = client, name

    def disconnect(self):
        AUTH_FILE.unlink(missing_ok=True)
        self.client = self.name = None

    def create_playlist(self, name, privacy, video_ids, description=""):
        name = (name or "").strip()
        if not name:
            raise UserError("Give the playlist a name.")
        if len(name) > 150 or re.search(r"[<>]", name):
            raise UserError("Playlist names can be up to 150 characters and can't contain < or >.")
        if privacy not in PRIVACY:
            raise UserError("Privacy must be private, unlisted or public.")
        video_ids = list(dict.fromkeys(video_ids))
        if not video_ids:
            raise UserError("Select at least one song.")
        if not all(isinstance(v, str) and re.fullmatch(r"[\w-]{11}", v) for v in video_ids):
            raise UserError("One of the selected songs has an invalid ID.")
        if not self.client:
            raise UserError("Connect your YouTube Music account first.")

        try:
            playlist = self.client.create_playlist(name, description, privacy_status=privacy)
        except requests.RequestException as e:
            raise UserError(
                "The connection dropped while creating the playlist. Check your YouTube Music library before "
                "trying again, because it may already exist."
            ) from e
        except Exception as e:
            raise UserError(f"YouTube Music didn't create the playlist. {e}") from e
        if not isinstance(playlist, str):
            raise UserError("YouTube Music didn't create the playlist. Your sign-in may have expired; connect again.")

        failed, interrupted = [], False
        for i in range(0, len(video_ids), CHUNK):
            try:
                failed += self._add(playlist, video_ids[i : i + CHUNK])
            except requests.RequestException:
                # The batch may or may not have been saved; resending could duplicate it.
                failed += video_ids[i:]
                interrupted = True
                break
        return {
            "url": f"https://music.youtube.com/playlist?list={playlist}",
            "added": len(video_ids) - len(failed),
            "failed": failed,
            "interrupted": interrupted,
        }

    def _add(self, playlist, ids):
        """Add a batch and return the IDs refused. One bad song rejects a whole
        batch, so a refused batch is split until the bad song is isolated."""
        try:
            result = self.client.add_playlist_items(playlist, ids, duplicates=True)
            if "SUCCEEDED" in str(result.get("status") if isinstance(result, dict) else result):
                return []
        except requests.RequestException:
            raise
        except Exception:
            pass
        if len(ids) == 1:
            return ids
        half = len(ids) // 2
        return self._add(playlist, ids[:half]) + self._add(playlist, ids[half:])
