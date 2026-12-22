import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import account
import matcher
import parser


def raws(name, text):
    return [t["raw"] for t in parser.parse(name, text)]


class Parsing(unittest.TestCase):
    def test_text(self):
        text = "# mix\n1. Queen - Bohemian Rhapsody (5:55)\n\n- 99 Problems – JAY-Z\n#1 Crush - Garbage\n10:15 Saturday Night - The Cure\n"
        self.assertEqual(raws("a.txt", text), ["Queen - Bohemian Rhapsody", "99 Problems – JAY-Z", "#1 Crush - Garbage", "10:15 Saturday Night - The Cure"])

    def test_both_orders_are_tried(self):
        self.assertEqual(parser.parse_line("A1 - B1")["candidates"], [["B1", "A1"], ["A1", "B1"]])

    def test_by_inside_title(self):
        c = parser.parse_line("Stand by Me by Ben E. King")["candidates"]
        self.assertIn(["Stand by Me", "Ben E. King"], c)
        self.assertIn(["Stand by Me", ""], parser.parse_line("Stand by Me")["candidates"])

    def test_youtube_link(self):
        for url in ("https://youtu.be/dQw4w9WgXcQ?si=x", "https://music.youtube.com/watch?list=ab&v=dQw4w9WgXcQ", "[x](https://www.youtube.com/watch?v=dQw4w9WgXcQ)"):
            self.assertEqual(parser.parse("a.md", url)[0]["video_id"], "dQw4w9WgXcQ")

    def test_markdown(self):
        text = "---\ntitle: x\n---\n# Head\nSome intro words.\n\n- [x] **Sade** - *Smooth Operator*\n* Prince - Kiss\n\n|Artist|Song|\n|---|---|\n|ABBA|SOS|\n"
        self.assertEqual(raws("a.md", text), ["Sade - Smooth Operator", "Prince - Kiss", "ABBA - SOS"])

    def test_csv(self):
        self.assertEqual(raws("a.csv", 'Track Name,Artist Name(s)\n"Hello, Goodbye",The Beatles\n'), ["The Beatles - Hello, Goodbye"])
        self.assertEqual(raws("a.csv", "Artist;Title\r\nABBA;SOS\r\n"), ["ABBA - SOS"])
        self.assertEqual(raws("a.csv", "Prince,Kiss\nABBA,SOS\n"), ["Prince - Kiss", "ABBA - SOS"])
        self.assertEqual(raws("a.csv", "Song\nHello, Goodbye\nPrince - Kiss\n"), ["Hello, Goodbye", "Prince - Kiss"])
        self.assertEqual(parser.parse("a.csv", ""), [])

    def test_other_types_refused(self):
        with self.assertRaises(ValueError):
            parser.parse("a.pdf", "x")


class Scoring(unittest.TestCase):
    def s(self, line, title, *artists):
        return matcher.score(parser.parse_line(line), {"title": title, "artists": list(artists), "album": ""})

    def test_scores(self):
        self.assertGreaterEqual(self.s("Dreams - Fleetwood Mac", "Dreams (2004 Remaster)", "Fleetwood Mac"), matcher.GOOD)
        self.assertGreaterEqual(self.s("Fleetwood Mac - Dreams", "Dreams", "Fleetwood Mac"), matcher.GOOD)
        self.assertLess(self.s("Fleetwood Mac - Dreams", "Dreams", "The Cranberries"), matcher.POSSIBLE)
        self.assertLess(self.s("Queen - Bohemian Rhapsody", "Bohemian Rhapsody (Live)", "Queen"), matcher.GOOD)
        self.assertGreaterEqual(self.s("Oasis - Live Forever", "Live Forever", "Oasis"), matcher.GOOD)
        self.assertLess(self.s("Bohemian Rhapsody", "Bohemian Rhapsody", "Queen"), matcher.GOOD)
        self.assertGreaterEqual(self.s("YOASOBI - アイドル", "アイドル", "YOASOBI"), matcher.GOOD)


COOKIE = "SID=a; __Secure-3PAPISID=abc/def; X=1"


class SignIn(unittest.TestCase):
    def test_formats(self):
        texts = [
            f"curl 'https://music.youtube.com/youtubei/v1/browse' \\\n  -H 'accept: */*' \\\n  -b '{COOKIE}' \\\n  -H 'x-goog-authuser: 1' \\\n  --data-raw '{{}}'",
            f"curl 'https://music.youtube.com' -H $'Cookie: {COOKIE}' -H 'X-Goog-AuthUser: 1'",
            f"POST /youtubei/v1/browse HTTP/2\nHost: music.youtube.com\nX-Goog-AuthUser: 1\nCookie: {COOKIE}\n",
            f"accept\n*/*\ncookie\n{COOKIE}\nx-goog-authuser\n1\n",
            f'fetch("https://x", {{\n  "headers": {{\n    "cookie": "{COOKIE}",\n    "x-goog-authuser": "1"\n  }}}});',
        ]
        for text in texts:
            self.assertEqual(account.parse_request(text), {"cookie": COOKIE, "x-goog-authuser": "1"}, text)

    def test_any_youtubei_request_works(self):
        text = f"curl 'https://music.youtube.com/youtubei/v1/account/account_menu?prettyPrint=false' -H 'accept: */*' -b '{COOKIE}'"
        self.assertEqual(account.parse_request(text), {"cookie": COOKIE})

    def test_signed_out(self):
        with self.assertRaises(account.UserError):
            account.parse_request("curl 'https://music.youtube.com' -H 'accept: */*'")

    def test_saved_privately_and_deleted(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(account, "AUTH_FILE", Path(d) / "t" / "auth.json"), \
                mock.patch.object(account, "OLD_FOLDER", Path(d) / "old"), \
                mock.patch.object(account.YTMusic, "get_account_info", return_value={"accountName": "Me"}):
            a = account.Account()
            a.connect(f"Cookie: {COOKIE}")
            self.assertEqual(account.AUTH_FILE.stat().st_mode & 0o777, 0o600)
            b = account.Account()
            b.restore()
            self.assertEqual(b.name, "Me")
            b.disconnect()
            self.assertFalse(account.AUTH_FILE.exists())


    def test_sign_in_survives_the_rename(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(account, "AUTH_FILE", Path(d) / "new" / "auth.json"), \
                mock.patch.object(account, "OLD_FOLDER", Path(d) / "old"), \
                mock.patch.object(account.YTMusic, "get_account_info", return_value={"accountName": "Me"}):
            account.OLD_FOLDER.mkdir()
            (account.OLD_FOLDER / "auth.json").write_text('{"cookie": "%s"}' % COOKIE)
            a = account.Account()
            a.restore()
            self.assertEqual(a.name, "Me")
            self.assertFalse(account.OLD_FOLDER.exists())
            a.disconnect()
            self.assertFalse(account.AUTH_FILE.exists())


class FakeClient:
    def __init__(self, bad=(), drop_after=None):
        self.bad, self.drop_after, self.items, self.calls = bad, drop_after, [], 0

    def create_playlist(self, name, description, privacy_status):
        self.name, self.privacy = name, privacy_status
        return "PLx"

    def add_playlist_items(self, playlist, ids, duplicates):
        self.calls += 1
        if self.drop_after is not None and self.calls > self.drop_after:
            raise requests.Timeout()
        if set(ids) & set(self.bad):
            raise Exception("HTTP 400")
        self.items += ids
        return {"status": "STATUS_SUCCEEDED"}


class Creating(unittest.TestCase):
    ids = [f"video{i:06d}" for i in range(120)]

    def make(self, client, ids=None, privacy="PRIVATE", name="Mix"):
        a = account.Account()
        a.client = client
        return a.create_playlist(name, privacy, ids or self.ids)

    def test_order_and_repeats(self):
        c = FakeClient()
        r = self.make(c, self.ids + self.ids[:3])
        self.assertEqual((c.items, r["added"], c.privacy), (self.ids, 120, "PRIVATE"))

    def test_bad_song_is_isolated(self):
        c = FakeClient(bad=[self.ids[60]])
        r = self.make(c)
        self.assertEqual((r["failed"], r["added"]), ([self.ids[60]], 119))
        self.assertEqual(c.items, [i for i in self.ids if i != self.ids[60]])

    def test_dropped_connection_is_not_resent(self):
        c = FakeClient(drop_after=1)
        r = self.make(c)
        self.assertEqual((r["added"], r["interrupted"], c.calls), (50, True, 2))

    def test_refusals(self):
        for kw in ({"name": " "}, {"name": "a<b"}, {"privacy": "x"}, {"ids": ["nope"]}):
            with self.assertRaises(account.UserError):
                self.make(FakeClient(), **kw)


if __name__ == "__main__":
    unittest.main()
