"""Search YouTube Music for a parsed track and score how well each result fits."""
import re
import time
import unicodedata
from difflib import SequenceMatcher

GOOD, POSSIBLE = 0.82, 0.6

_VERSIONS = ["live", "karaoke", "cover", "remix", "instrumental", "sped up", "slowed", "nightcore",
             "tribute", "acoustic", "demo", "8d", "lullaby", "made famous", "originally performed", "in the style of"]
_NOISE = re.compile(
    r"\s*[(\[][^)\]]*\b(?:feat|ft|featuring|with|remaster(?:ed)?|official|lyrics?|audio|visuali[sz]er|hd|hq|4k)\b[^)\]]*[)\]]"
    r"|\s+(?:feat|ft|featuring)\.?\s.*$"
    r"|\s+-\s+[^-]*\bremaster(?:ed)?\b.*$", re.I)


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).casefold()
    s = re.sub(r"['’‘`´]", "", s.replace("&", " and "))
    return " ".join(re.sub(r"[\W_]+", " ", s).split()) or s.strip()


def _ratio(a, b):
    return SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0


def _title_score(want, got):
    want, got = _NOISE.sub("", want), _NOISE.sub("", got)
    bare = lambda s: norm(re.sub(r"\s*[(\[].*?[)\]]", "", s))
    return max(_ratio(norm(want), norm(got)), _ratio(bare(want), bare(got)) - 0.05)


def _artist_score(want, artists):
    trim = lambda s: re.sub(r"^the ", "", norm(s))
    wanted = [want] + re.split(r"\s*[,;/]\s*|\s+(?:&|and|x|feat\.?|ft\.?|featuring)\s+", want, flags=re.I)
    got = artists + [" ".join(artists)]
    return max((_ratio(trim(w), trim(g)) for w in wanted if w.strip() for g in got), default=0.0)


def _word_score(raw, words):
    a, b = set(norm(_NOISE.sub("", raw)).split()) - {"by"}, set(norm(words).split()) - {"by"}
    return 2 * len(a & b) / (len(a) + len(b)) if a and b else 0.0


def score(track, result):
    title, artists = result["title"], result["artists"]
    best = 0.0
    for want_title, want_artist in track["candidates"]:
        t = _title_score(want_title, title)
        if want_artist:
            a = _artist_score(want_artist, artists)
            s = 0.6 * t + 0.4 * a
            if a < 0.6 or t < 0.6:  # right song by someone else, or the reverse
                s = min(s, 0.5)
        else:
            s = 0.75 * t  # a title alone can't confirm the artist
        best = max(best, s)
    # Covers "daft punk one more time", and videos titled "Artist - Song".
    clean = _NOISE.sub("", title)
    words = max(_word_score(track["raw"], clean + " " + " ".join(artists)), _word_score(track["raw"], clean) - 0.05)
    has_artist_word = set(norm(" ".join(artists)).split()) & set(norm(track["raw"]).split())
    if words >= 0.85 and has_artist_word:
        best = max(best, words * 0.97)

    wanted, found = f" {norm(track['raw'])} ", f" {norm(title + ' ' + result['album'])} "
    if any(f" {v} " in found and f" {v} " not in wanted for v in _VERSIONS):
        best -= 0.25
    elif any(f" {v} " in wanted and f" {v} " not in found for v in _VERSIONS):
        best -= 0.15
    return max(0.0, round(best, 3))


def simplify(r):
    return {
        "videoId": r["videoId"],
        "title": r.get("title") or "",
        "artists": [a["name"] for a in r.get("artists") or [] if a.get("name")],
        "album": (r.get("album") or {}).get("name") or "",
        "duration": r.get("duration") or "",
        "thumbnail": ((r.get("thumbnails") or [{}])[0]).get("url") or "",
        "kind": r.get("resultType") or "song",
    }


def _retry(call, attempts=3):
    for i in range(attempts):
        try:
            return call()
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(1.5 * 2 ** i)


def _search(client, query, kind):
    found = _retry(lambda: client.search(query, filter=kind, limit=10))
    return [simplify(r) for r in found[:10] if r.get("videoId") and r.get("isAvailable", True)]


def from_video_id(client, vid):
    details = (_retry(lambda: client.get_song(vid)) or {}).get("videoDetails")
    if not details:
        return None
    secs = int(details.get("lengthSeconds") or 0)
    return {
        "videoId": vid,
        "title": details.get("title") or vid,
        "artists": [details["author"]] if details.get("author") else [],
        "album": "",
        "duration": f"{secs // 60}:{secs % 60:02d}" if secs else "",
        "thumbnail": ((details.get("thumbnail") or {}).get("thumbnails") or [{}])[0].get("url") or "",
        "kind": "link",
    }


def match(client, track):
    """Return {"status": good|possible|none, "choice": result|None, "options": [...]}"""
    if track.get("video_id"):
        found = from_video_id(client, track["video_id"])
        return {"status": "good" if found else "none", "choice": found, "options": [found] if found else []}

    results = _search(client, track["query"], "songs")
    ranked = _rank(track, results)
    if not ranked or ranked[0]["score"] < GOOD:
        ranked = _rank(track, results + _search(client, track["query"], "videos"))
    top = ranked[0]["score"] if ranked else 0
    status = "good" if top >= GOOD else "possible" if top >= POSSIBLE else "none"
    return {"status": status, "choice": ranked[0] if ranked else None, "options": ranked[:6]}


def _rank(track, results):
    unique = {}
    for i, r in enumerate(results):
        # Slight preference for YouTube Music's own order, and for songs over videos.
        order = score(track, r) - 0.004 * i - (0.03 if r["kind"] == "video" else 0)
        unique.setdefault(r["videoId"], (order, {**r, "score": score(track, r)}))
    return [r for _, r in sorted(unique.values(), key=lambda x: -x[0])]
