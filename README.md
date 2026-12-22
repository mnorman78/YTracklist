# YTracklist

Turns a `.txt`, `.md` or `.csv` song list into a YouTube Music playlist. It runs on your computer.

## Start it

1. Download `YTracklist.zip` from the [latest release](https://github.com/mnorman78/YTracklist/releases/latest) and unzip it. It needs macOS 14.5 or later. It's built for Intel Macs; Apple silicon Macs need Rosetta, and that hasn't been tested.
2. Move `YTracklist.app` to your Applications folder and open it. It isn't notarized by Apple, so macOS blocks it the first time. On macOS 14, Control-click the app and choose **Open**. On macOS 15 or later, try to open it, then go to **System Settings → Privacy & Security** and choose **Open Anyway**.

Closing the window quits the app.

## Make a playlist

1. Choose a file.
2. Name the playlist. It's private unless you pick unlisted or public.
3. Check the matches. Use **Change** to pick another version, search again or paste a YouTube link. **Review next** jumps to each uncertain song, and **Needs review** shows only those.
4. Connect YouTube Music (first time only) and create the playlist.

## File formats

- **Text:** one song per line. `Artist - Title`, `Title - Artist`, `Title by Artist`, a bare title or a YouTube link all work. Numbering, bullets and durations are ignored, and so are lines starting with `# `.
- **Markdown:** lists, checklists and tables. If the file has none, each line is read as a song. Headings are skipped.
- **CSV:** columns such as `Title` / `Track Name` and `Artist` / `Artist Name(s)`. Without a header, the first two columns are used. Commas, semicolons and tabs all work.

See `samples/` for examples.

## Connecting your account

YouTube Music has no official API, so this uses the unofficial library [ytmusicapi](https://ytmusicapi.readthedocs.io), which works through a copy of your browser's signed-in request. The app shows the steps. Searching works without connecting.

The copied sign-in works like a password. It's saved in `~/.ytracklist/auth.json`, readable only by your macOS user, and sent only to YouTube Music. **Disconnect** deletes it. Signing out of YouTube Music in that browser also ends it. If Google changes how YouTube Music works, run `.venv/bin/pip install -U ytmusicapi`, then rebuild the app.

## Building the app

`./macos/build.sh` rebuilds `YTracklist.app` after a code change. It needs Python 3.10 or newer and Apple's command line tools. The app is built for the processor type of the Mac you build it on.

To run without the app, use `./start.command`, which opens YTracklist in your browser.

## Tests

`.venv/bin/python -m unittest discover -s tests`

## License

YTracklist is available under the [MIT license](LICENSE).
