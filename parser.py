"""Turn the text of a .txt, .md or .csv file into a list of tracks.

A track is {"raw", "query", "candidates", "video_id"}. `candidates` holds every
plausible (title, artist) reading of the line: "A - B" doesn't say which side is
the artist, so the matcher tries both and lets the search results decide.
"""
import csv
import io
import re

YOUTUBE_ID = re.compile(
    r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:[^\s#]*?&)?v=|shorts/|embed/|live/))([\w-]{11})(?![\w-])"
)
TITLE_COLUMNS = ["title", "track name", "track title", "song title", "song name", "track", "song", "name"]
ARTIST_COLUMNS = ["artist", "artists", "artist name", "artist names", "track artist", "album artist", "performer", "band"]

_BULLET = re.compile(r"^\s*(?:[-*+•‣◦·]\s+|#?\d{1,4}\s*[.)\]:]\s+)")
_CHECKBOX = re.compile(r"^\s*\[[ xX]\]\s+")
_DURATION = re.compile(r"\s*(?:[-–—|,]\s*)?[(\[]?\b(?:\d{1,2}:)?\d{1,2}:\d{2}[)\]]?\s*$")
_DASH = re.compile(r"\s+[-–—|~]+\s+|\t+")
_VERSION_NOTE = re.compile(r"^(?:\d{4}\s+)?(?:digital(?:ly)?\s+)?remaster(?:ed)?(?:\s+\d{4})?(?:\s+version)?$", re.I)


def video_id(text):
    match = YOUTUBE_ID.search(text)
    return match.group(1) if match else None


def parse(filename, text):
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "csv":
        return _parse_csv(text)
    if ext in ("md", "markdown"):
        return _parse_markdown(text)
    if ext == "txt":
        return _parse_lines(text.split("\n"))
    raise ValueError("Choose a .txt, .md or .csv file.")


def parse_line(line):
    """Read one free-form line. Returns None if there is no song on it."""
    line = line.strip()
    vid = video_id(line)
    if vid:
        return _track(line, [], vid)
    line = _BULLET.sub("", line, count=1)
    line = _CHECKBOX.sub("", line, count=1)
    line = _DURATION.sub("", line).strip()
    if not re.search(r"\w", line) or re.fullmatch(r"https?://\S+", line):
        return None

    parts = [p.strip(" \"“”") for p in _DASH.split(line)]
    parts = [p for p in parts if p and not _VERSION_NOTE.match(p)]
    if not parts:
        return None
    if len(parts) > 1:
        pairs = []
        for i in {1, len(parts) - 1}:
            left, right = " - ".join(parts[:i]), " - ".join(parts[i:])
            pairs += [(right, left), (left, right)]
        return _track(line, pairs, query=" ".join(parts))

    # No dash. "by" and commas may separate title and artist, or belong to the
    # title ("Stand by Me"), so keep the whole line as a reading too.
    whole = parts[0]
    pairs = [(whole, "")]
    for m in re.finditer(r"\s+by\s+", whole, re.I):
        pairs.append((whole[: m.start()].strip(" \"“”,"), whole[m.end():].strip(" \"“”")))
    for m in re.finditer(r",\s+", whole):
        left, right = whole[: m.start()].strip(), whole[m.end():].strip()
        pairs += [(right, left), (left, right)]
    return _track(whole, pairs)


def _track(raw, candidates, vid=None, query=None):
    return {
        "raw": raw,
        "query": query or raw,
        "candidates": [list(c) for c in candidates if c[0]],
        "video_id": vid,
    }


def _parse_lines(lines):
    # "# " marks a comment; "#1 Crush" is a song.
    return [t for t in (parse_line(l) for l in lines if not re.match(r"\s*#+\s", l)) if t]


def _strip_markdown(s):
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)

    def link(m):  # keep YouTube links, since they name the exact track
        return m.group(2) if video_id(m.group(2)) else m.group(1)

    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)[^)]*\)", link, s)
    s = re.sub(r"(\*\*|__|~~|`)(.+?)\1", r"\2", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)(?<!\s)\*(?![\w*])", r"\1", s)
    s = re.sub(r"(?<!\w)_(?!\s)([^_]+?)(?<!\s)_(?!\w)", r"\1", s)
    return re.sub(r"\\([\\`*_{}\[\]()#+\-.!|>~])", r"\1", s)


def _parse_markdown(text):
    text = re.sub(r"\A---\n.*?\n---\s*(?:\n|\Z)", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    items, prose, table = [], [], []

    def flush():
        # The row above the |---| rule is the header.
        if len(table) > 1 and all(re.fullmatch(r":?-+:?", c) for c in table[1]):
            items.extend(_rows_to_tracks([table[0]] + table[2:], header=True))
        elif table:
            items.extend(_rows_to_tracks(list(table)))
        table.clear()

    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("|"):
            cells = re.split(r"(?<!\\)\|", stripped.strip("|"))
            table.append([_strip_markdown(c.strip()) for c in cells])
            continue
        flush()
        if not stripped or re.match(r"#{1,6}\s|```|~~~", stripped) or re.fullmatch(r"[-*_=\s]{3,}", stripped):
            continue
        track = parse_line(_strip_markdown(re.sub(r"^\s*(?:>\s*)+", "", line)))
        if track:
            (items if _BULLET.match(line) else prose).append(track)
    flush()
    # With lists or tables present, loose paragraphs are commentary.
    return items or prose


def _parse_csv(text):
    lines = [l for l in text.split("\n") if l.strip()]
    if not lines:
        return []
    delimiter = max(",;\t|", key=lines[0].count)
    if not lines[0].count(delimiter):
        # One column: commas further down belong to the songs.
        cells = [l.strip().strip('"').replace('""', '"') for l in lines]
        start = 1 if _norm_header(cells[0]) in TITLE_COLUMNS else 0
        return [t for t in map(parse_line, cells[start:]) if t]
    return _rows_to_tracks(list(csv.reader(io.StringIO(text), delimiter=delimiter)))


def _norm_header(cell):
    return re.sub(r"[^a-z]+", " ", cell.lower().replace("(s)", "s")).strip()


def _rows_to_tracks(rows, header=False):
    rows = [[c.strip() for c in r] for r in rows if any(c.strip() for c in r)]
    if not rows:
        return []
    names = [_norm_header(c) for c in rows[0]]
    title_col = next((names.index(n) for n in TITLE_COLUMNS if n in names), None)
    artist_col = next((names.index(n) for n in ARTIST_COLUMNS if n in names), None)
    # A lone "name"-like cell could be data, so a header needs a second known column.
    known = set(TITLE_COLUMNS + ARTIST_COLUMNS + ["album", "album name", "duration", "url", "link", "year", "isrc", "genre"])
    has_header = header or sum(n in known for n in names) >= 2
    if has_header:
        rows = rows[1:]
    else:
        title_col = artist_col = None

    tracks = []
    for row in rows:
        cell = lambda i: row[i] if i is not None and i < len(row) else ""
        vid = next((v for v in map(video_id, row) if v), None)
        title, artist = cell(title_col), cell(artist_col)
        if title and artist:
            tracks.append(_track(f"{artist} - {title}", [(title, artist)], vid, f"{artist} {title}"))
        elif vid:
            tracks.append(_track(title or next(c for c in row if video_id(c)), [], vid))
        elif title:
            tracks.append(parse_line(title))
        elif title_col is None:
            cells = [c for c in row if c]
            if len(cells) > 1 and re.fullmatch(r"#?\d{1,4}\.?", cells[0]):
                cells = cells[1:]
            if len(cells) > 1:
                a, b = cells[:2]
                tracks.append(_track(f"{a} - {b}", [(b, a), (a, b)], None, f"{a} {b}"))
            else:
                tracks.append(parse_line(cells[0]))
    return [t for t in tracks if t]
