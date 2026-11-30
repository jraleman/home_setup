# Free movies builder

Fills Kodi's **Movies** library with free, legal movies from two places:

| Source | What | Ads | Folder |
|---|---|---|---|
| [Internet Archive](https://archive.org) | About 180 public-domain classics, mostly before 1964, streamed straight from archive.org | No | `/storage/movies/Internet Archive/` |
| [Pluto TV](https://pluto.tv) | 250 of Pluto's free on-demand movies (US only), from the 1930s to now | Yes, Pluto's | `/storage/movies/Pluto TV/` |

They show up together on the **Movies** menu item, tagged *Internet Archive*
or *Pluto TV*, and work like any library movie: rows, genres, watched status,
resume.

## How the movies are picked

**Internet Archive** (`build-free-movies.py`, first part):

1. **Which films are public domain.** It asks [Wikidata](https://www.wikidata.org)
   for films marked as public domain (in the US, or with no country given)
   that have an Internet Archive copy and a TMDb ID. Uploads that aren't
   public domain (archive.org has plenty) are left out this way.
2. **Genres.** It keeps films in your genres (below) and drops documentaries,
   propaganda, shorts and sexploitation.
3. **Popularity.** It ranks films by their total views on archive.org (all
   copies together) and drops any under 5,000 views. Most of those are
   forgotten silent dramas.
4. **The copy to play.** For each film it picks the best copy: the highest
   resolution MP4 or MKV that's at least 40 minutes long and at most 8 Mbps
   (so it streams smoothly). Most are 480p, a few 720p/1080p, some older
   silents lower.

Examples: Night of the Living Dead, His Girl Friday, House on Haunted Hill,
Metropolis, The Cabinet of Dr. Caligari, Detour, Carnival of Souls, The
Little Shop of Horrors, and Keaton's The General and Go West.

**Pluto TV** (second part): it reads Pluto's on-demand catalogue (about
16,000 movies) and keeps the ones in your genres that are at least an hour
long. Pluto's *Most Popular*, *Trending*, *Top Titles*, *Staff Picks* and
*Award-Winning* rows go first, then everything else in Pluto's own order.
Movies leaving Pluto within a week aren't added, and movies the Internet
Archive already has (same title, year ±1) are skipped, because that copy has
no ads. Examples: The Matrix, GoodFellas, Clue, Annie Hall, The Apartment,
Arrival, Airplane!, Day of the Dead.

In both, genres take turns, so one genre can't fill the list.

## What it writes

One folder per movie:

```
/storage/movies/Internet Archive/Night of the Living Dead (1968)/
  Night of the Living Dead (1968).strm   the archive.org file to play
  Night of the Living Dead (1968).nfo    the film's TMDb ID, plus the tag "Internet Archive"
/storage/movies/Pluto TV/Clue (1985)/
  Clue (1985).strm                       plugin://plugin.video.plutovod/?action=play&id=…
  Clue (1985).nfo                        Pluto's plot, cast, rating, poster and fanart
```

For Internet Archive films, Kodi's TMDb scraper reads the `.nfo` and adds
the plot, cast, posters and fanart. Pluto TV movies carry Pluto's own details
and artwork, so Kodi doesn't look them up.

Pluto's stream links expire after a few hours, so a Pluto `.strm` points at
the small add-on [`plugin.video.plutovod`](../kodi-addons/plugin.video.plutovod/).
When you press play, it starts a Pluto session and hands Kodi a fresh link.
The streams are HLS with AES-128 (not DRM), played by InputStream Adaptive.
Pluto only answers browsers, so the builder and the add-on identify
themselves as Chrome, the way Pluto's web app does.

After writing, the script asks Kodi (JSON-RPC, `127.0.0.1:8080`) to scan the
folder. When the scan is done, it asks Kodi to clean the library, which takes
out movies whose folders were removed. Kodi won't clean while it's scanning,
so the script waits for the scan, up to 15 minutes. Only the Python standard
library is used, so it runs on LibreELEC as-is.

## Install on the Pi

From the `scripts` folder on your computer:

```bash
scp free-movies/build-free-movies.py free-movies/free-movies.example.json \
    free-movies/free-movies.service free-movies/free-movies.timer root@192.168.1.3:/storage/
scp -r kodi-addons/plugin.video.plutovod root@192.168.1.3:/storage/.kodi/addons/
ssh root@192.168.1.3 '
  mkdir -p /storage/free-movies /storage/movies /storage/.config/system.d
  mv /storage/build-free-movies.py /storage/free-movies/
  mv /storage/free-movies.example.json /storage/free-movies/free-movies.json
  mv /storage/free-movies.service /storage/free-movies.timer /storage/.config/system.d/
  systemctl daemon-reload
  kodi-send --action=UpdateLocalAddons
'
```

Enable the add-on (*Settings → Add-ons → My add-ons → Video add-ons →
Pluto TV Movies → Enable*), or over the network:

```bash
curl -s -H 'Content-Type: application/json' http://192.168.1.3:8080/jsonrpc \
  -d '{"jsonrpc":"2.0","id":1,"method":"Addons.SetAddonEnabled","params":{"addonid":"plugin.video.plutovod","enabled":true}}'
```

Then add the folder to Kodi as a **Movies** source, once:

1. *Videos → Files → Add videos… → Browse* → `/storage/movies/` → name it
   `Movies` → **OK**.
2. *This directory contains:* **Movies**. Information provider: **The Movie
   Database Python**. Leave *Movies are in separate folders* off (each file
   already has the movie's name) and turn **Scan recursively** on.
3. Answer **No** when Kodi asks to refresh the information (there's nothing
   to refresh yet).

Finally, fill it and turn on the daily refresh:

```bash
ssh root@192.168.1.3 '
  systemctl start free-movies.service        # first run, about 2 minutes, then Kodi scans
  systemctl enable --now free-movies.timer   # then daily at 05:15
'
```

Kodi's scan of about 430 movies takes 3–5 minutes. The same folder works for
your own films later: put them next to the others (e.g. `/storage/movies/Mine/`),
or add your NAS as another Movies source.

## Settings

`/storage/free-movies/free-movies.json` (from
[`free-movies.example.json`](free-movies.example.json)). Leave a setting out
to keep its default.

| Setting | Default | What |
|---|---|---|
| `genres` | all four | Any of `family` (animation, family, fairy tales, Christmas; Pluto: Children & Family, Anime), `horror-scifi` (horror, science fiction, monsters, fantasy, paranormal), `crime` (noir, crime, thrillers, mysteries), `comedy-silent` (comedies, and silent films from the Internet Archive) |
| `archive.max` | `200` | Most Internet Archive films. `0` removes them all |
| `archive.min_views` | `5000` | Leave out films with fewer views on archive.org. Lower it for more (and more obscure) films |
| `archive.min_minutes` | `40` | Shortest film |
| `archive.max_mbps` | `8` | Skip copies with a higher bitrate (they'd stutter) |
| `pluto.max` | `250` | Most Pluto TV movies. `0` removes them all |
| `pluto.min_minutes` | `60` | Shortest movie |
| `pluto.skip_leaving_days` | `7` | Don't add movies Pluto removes within this many days |
| `exclude` | The Birth of a Nation | Titles that are never added. Adding a title here removes it from the library on the next run |

After editing: `systemctl start free-movies.service`.

## How the daily run behaves

- Movies already in the library stay as long as they still qualify (for
  Pluto: until their last day on Pluto), so watched status and resume points
  survive. Only the gaps get new picks.
- Pluto's catalogue changes every month, so expect a handful of Pluto movies
  to come and go each week.
- Wikidata's list is cached in `/storage/free-movies/cache/`, along with
  archive.org's details for each film (30 days) and view counts (a week).
  A typical run takes under a minute.
- If Wikidata can't be reached (its query service rate-limits during busy
  times), the last list is used. If archive.org or Pluto can't be reached,
  that source's movies are left as they are.
- The script only removes folders it made itself (listed in
  `/storage/free-movies/state.json`), never anything else under
  `/storage/movies/`.

## Useful commands

```bash
journalctl -u free-movies.service -n 20 -o cat   # last run's output
systemctl start free-movies.service              # rebuild now
systemctl list-timers free-movies.timer          # next scheduled run
grep plutovod /storage/.kodi/temp/kodi.log       # Pluto playback messages
```

- **An Internet Archive film won't play:** usually archive.org has taken that
  copy down. The daily run notices once the film's cached details expire
  (within 30 days) and picks another copy or another film. To check sooner,
  delete `/storage/free-movies/cache/<archive.org id>.json` and rebuild.
- **A Pluto movie won't play** ("Pluto TV couldn't be reached"): Pluto is
  down, or has changed how its web app talks to it. If it's every Pluto
  movie for more than a day, set `pluto.max` to `0` to take them out of the
  library until the add-on is fixed.
