# Ideas: content to show during live-TV ad breaks

A brainstorm from 2026-12-04, kept for later sessions and last updated
2026-12-11. The goal: during an ad break on Live TV (or a Pluto movie),
cover the ad with something for the family instead.

## Status

| Part | State |
|---|---|
| Overlay player: [`service.livingroom.breaks`](../../scripts/kodi-addons/service.livingroom.breaks/) ("Break Time") | Built 2026-12-04, now 1.3.0; see the [README](../../scripts/kodi-addons/README.md#break-time) |
| Quiz redesign: short questions at three levels, ~500 football questions taking turns with general ones, moving aurora background | Built 2026-12-11 (the user's choices that day, below) |
| Cards: trivia (#16), today in history (#18), memes (#23) | Built with the player, each switchable in the add-on's settings |
| Stretch break (#24) | Built as the fallback card (`pause`) when nothing is cached yet |
| Live TV: cover comes up 3 s early | Built 2026-12-05 (*Come up this early on Live TV*, 0–10 s). See [Break timing](#break-timing) |
| On/off switch for the house | Built 2026-12-05: **Cover ads with cards** in the web remote's full player |
| Countdowns (#9) | Dropped from the first build (the user's choice, 2026-12-04) |
| Music instead of ads (#26) | Tried 2026-12-04, not possible as hoped; see #26 |
| Everything else below | Not started |

Decisions made on 2026-12-11 (Break Time 1.3.0):
- **Background:** one slowly moving gradient (an aurora) behind every card,
  chosen over themed art per card or daily photos.
- **Trivia, short and quick:** questions of one line (two at most), short
  answers, 10 s to think and 5 s for the answer, so more fit in a break.
- **A general challenge:** easy, medium and hard, shown on the card; each
  break climbs easy → medium → hard in rounds of two. Still kid-safe.
- **Football:** every other question, from a hand-written list (England,
  Europe and the Americas, Panama included), in English, with its own
  on/off setting.

Decisions made on 2026-12-04:
- **Audience:** a mixed family with young kids, so trivia is easy questions
  from family categories, and anything shown is filtered for kids.
- **Sound:** the ads are muted (Kodi's own mute) while the overlay is up.
- **Memes** replace family photos (#13) in the top 5. They come only from
  the family's own gallery, `https://www.jraleman.com/memes/`. The gallery
  includes adult memes, many not labelled `NSFW_`, so an allowlist was
  made by looking at every one: 188 of 436 allowed
  (`memes-allowed.json`). New gallery memes stay hidden until added.

## How it plugs in

`service.livingroom.ads` already says when a break is on, through
`Window(Home).Property(LivingRoom.Ad.Info)` (JSON: `ad`, `kind`, `source`,
`left` seconds in the break, `next` seconds to the next one, `at`, `exact`)
and a `JSONRPC.NotifyAll` from sender `livingroom.ads`, message `ad`. See the
[Ad Break Badge](../../scripts/kodi-addons/README.md#ad-break-badge) section.

Break Time is one overlay add-on with two halves:

1. **Fetchers** (`cards.py`) run on a schedule and save ready-made *cards*
   (JSON plus an image) to a cache folder.
2. When a break starts, the **player** mutes Kodi's own audio, shows cards
   chosen to fill `left`, then unmutes and fades out when the break ends.
   It mutes in Kodi rather than over CEC, because the TV's volume level
   can't be read, so a CEC mute could get out of step. A break never waits
   on the network: it only uses what's cached.

A new idea from the lists below is one more fetcher in `cards.py`, one more
card layout in the skin XML and one more on/off setting.

### Break timing

Live-channel break timing is an estimate. Checked on the TV on 2026-12-04
(ION Plus, an Amagi feed):

- The cover came up about 10 s after the ad started and left on time or a
  few seconds late. The error wobbles by about ±5 s from break to break,
  so no single `live_delay` on the AD badge fixes it.
- The user chose to **lean late at the end**: never lose any of the show,
  sometimes hear a few seconds of ad. The cover now leaves "right before
  the show starts", which is what they want.
- For the start, Break Time 1.2.0 comes up 3 s before the badge, using
  the badge's `next`. Checked on the 16:49 break: the cover opened 2.9 s
  before the badge's start.
- Making the timing exact (finding which segment Kodi really plays) was
  set aside: *not now*.

Still open: when the ads come on each channel we watch at home. Amagi
breaks seen so far lasted 4:00 to 4:15.

Effort: **S** an afternoon · **M** a day or two · **L** several days or
ongoing upkeep.

## News and information

| # | Idea | How it stays updated | Effort |
|---|---|---|---|
| 1 | **Three headlines**: local (KJZZ, azcentral) and national, one line each | RSS fetched every hour | S |
| 2 | **Good news only** (Good News Network, Positive News) | RSS fetched every hour | S |
| 3 | **Weather glance**: Tempe now and tomorrow, plus Mayfield and Panama City | Uses the weather data Kodi already has (weathertile) | S |
| 4 | **This week in Tempe**: events | Reuses `plugin.program.summary`'s weekly text | S |
| 5 | **Air, heat and sky**: air quality, UV, sunset, moon phase, ISS passes | AirNow API (free key); sunset and moon worked out locally | S–M |
| 6 | **Scores**: Suns, Cardinals, D-backs, ASU | ESPN's unofficial scoreboard JSON (can break without warning) | M |
| 7 | **Tech and gaming bites**: Hacker News top 3, game releases this week | HN API, plus RAWG (free key) | S |
| 8 | **New on your shows**: next episode, a show you follow has a new season | TMDb Helper / continuewatching data | M |

## Family and personal

| # | Idea | How it stays updated | Effort |
|---|---|---|---|
| 9 | **Countdowns**: days to holidays, trips, birthdays | A small JSON list, edited from the phone remote | S |
| 10 | **Family calendar**: today's and tomorrow's events, trash day | The calendar's secret iCal link, fetched every hour | M |
| 11 | **Chat highlights**: latest or pinned messages from the living room chat | Reads `chat.json` directly (the TV is still never a participant) | S |
| 12 | **Kudos wall**: "/kudos Sam for dinner" in the chat shows up in breaks | A chat command saves it to a list | M |
| 13 | **Photo memories**: "On this day" family photos | Folder or NAS scan by photo date, once a night | M |
| 14 | **Chore board**: who's on dishes and who's walking the dog | JSON rotated automatically each week; changes from the phone | M |
| 15 | **Messages from relatives** in Kentucky and Panama | A Telegram bot or email inbox they post to | L |

## Fun, learning and well-being

| # | Idea | How it stays updated | Effort |
|---|---|---|---|
| 16 | **Trivia**: question, then a countdown, then the answer at the end of the break | Open Trivia DB (free); keep 200 questions cached and refresh weekly | S–M |
| 17 | **Phone poll**: a "Pizza or tacos Friday?" question on TV, family votes on phones, results at the end | The web remote already gets live updates over NotifyAll | M–L |
| 18 | **Today in history** and **featured picture** | Wikipedia's daily feed API, already curated and family-safe | S |
| 19 | **NASA picture of the day** | APOD API, once a day | S |
| 20 | **Word of the day**, or a word in a language the family is learning | Wiktionary or Merriam-Webster RSS | S |
| 21 | **Fun fact or animal of the day** | A useless-facts API, or a list written once with 365 entries | S |
| 22 | **Motivational or positive quote** | ZenQuotes API, or our own list (better: no surprises) | S |
| 23 | **Memes** | Safest: family members submit them through the chat or a shared folder. Reddit feeds need NSFW filtering and still slip things through | M |
| 24 | **Stretch or breathing break**: "stand up, reach, 4-7-8 breath" animation | Fixed sequences, no updates needed | S |
| 25 | **Dinner idea**: random recipe card | TheMealDB (free) | S |
| 26 | **Music instead of ads**: mute the ad and play a station from the radio section with its name shown | The existing radio list; use a static background (projectM crashes when its settings change on screen) | S–M |
|  | *Tested 2026-12-04: not possible as hoped.* Kodi holds the HDMI audio itself, so nothing outside it can play, and its mute silences the sound-effect channel (`xbmc.playSFX`) too. Music could only play **over** the ad's sound, or by stopping the channel for the break (only where the break length is known). The user chose to keep muting. | | |
| 27 | **Window to the world**: a live-cam still (Panama Canal locks, explore.org animals) refreshed every minute | Snapshot URLs; a second video stream over live TV is fragile | M |

## Top 5

1. **Trivia with the answer reveal (#16).** It fits the shape of a break
   best: the countdown is the length of the break, and the answer arrives
   just as the show comes back. Interactive, free API, no upkeep.
2. **Family board (#9, #11, #12 together).** Countdowns, chat highlights
   and kudos make the breaks feel like *our* channel. Everything updates
   from the phones, and most of the plumbing (chat, web remote) exists.
3. **Weather and the week in Tempe (#3, #4).** Both data sources already
   run on the Pi, so it's nearly free and useful every time.
4. **Today in history / featured picture (#18).** Curated daily by
   Wikipedia and safe for kids: a good default card to fill any gap.
   Chosen over raw headlines (#1) because hard news isn't always welcome on
   a family TV; if news is wanted, use good-news only (#2).
5. ~~Photo memories (#13).~~ Replaced by **memes (#23)** from the family's
   own gallery, with a kid-safe allowlist (the user's choice, 2026-12-04).
   The stretch break (#24) is in too, as the fallback card when nothing
   has been fetched yet.

**First step built (2026-12-04):** the overlay player with trivia (#16),
today in history (#18) and memes (#23). The rest are just more fetchers in
`cards.py`.

**Next up**, from the top 5, in order of least work:

1. **Weather and the week in Tempe (#3, #4).** Both sources already run on
   the Pi.
2. **Family board (#11, #12, then #9).** Chat highlights first (it only
   reads `chat.json`), then kudos. Countdowns (#9) come back here if the
   user wants them; they were dropped from the first build only.

## Set aside

For Pluto **movies**, the whole playlist, ads included, is known in
advance, so their breaks could be skipped outright instead of covered. That
may conflict with Pluto's terms, so it's a separate decision, not part of
this plan.
