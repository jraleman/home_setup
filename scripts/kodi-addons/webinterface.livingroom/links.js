/* What a link plays as on the TV, shared by the remote (app.js) and the
   living room chat, which loads it from the remote at /links.js for its
   "Play on TV" buttons. Only decides; playing is up to each page.

   Each link goes to:
    - YouTube: the official YouTube add-on;
    - SoundCloud: the official SoundCloud add-on, when it's installed;
    - Spotify: nowhere, Spotify doesn't hand out playable links. It plays
      through Spotify Connect: the TV is a speaker in the Spotify app;
    - the rest, and any other page: plugin.video.livingroom.link (yt-dlp);
    - a direct media file (.mp4, .m3u8…): straight to Kodi. */
"use strict";

const Links = (() => {
  const LINK_ADDON = "plugin.video.livingroom.link", SC_ADDON = "plugin.audio.soundcloud";
  // The platforms in the remote's strip under the box. Logos (in the remote's
  // index.html): Simple Icons (CC0). Dark brand colours are white, on navy.
  const PLATFORMS = [
    { id: "youtube", name: "YouTube", color: "#ff0000", hosts: ["youtube.com", "youtu.be", "youtube-nocookie.com"], hint: "Videos, live streams and Shorts." },
    { id: "twitch", name: "Twitch", color: "#a970ff", hosts: ["twitch.tv"], hint: "Live channels, past broadcasts and clips." },
    { id: "kick", name: "Kick", color: "#53fc19", hosts: ["kick.com"], hint: "Live channels, videos and clips." },
    { id: "instagram", name: "Instagram", color: "#ff0069", hosts: ["instagram.com"], hint: "Public reels and videos. Some only open when you're logged in, and won't play." },
    { id: "tiktok", name: "TikTok", color: "#ffffff", hosts: ["tiktok.com"], hint: "Public videos." },
    { id: "x", name: "X", color: "#ffffff", hosts: ["x.com", "twitter.com"], hint: "Videos in public posts." },
    { id: "facebook", name: "Facebook", color: "#4b8eff", hosts: ["facebook.com", "fb.watch"], hint: "Public videos and reels." },
    { id: "vimeo", name: "Vimeo", color: "#1ab7ea", hosts: ["vimeo.com"], hint: "Public videos." },
    { id: "dailymotion", name: "Dailymotion", color: "#ffffff", hosts: ["dailymotion.com", "dai.ly"], hint: "Videos." },
    { id: "soundcloud", name: "SoundCloud", color: "#ff5500", hosts: ["soundcloud.com"], hint: "Tracks and playlists, on the TV's speakers." },
    { id: "spotify", name: "Spotify", color: "#1ed760", hosts: ["spotify.com", "spotify.link"], connect: true,
      hint: "Spotify doesn't play links. In the Spotify app, tap the devices icon and pick Living Room TV (Premium)." },
  ];
  const MEDIA = /\.(mp4|m4v|mkv|webm|mov|avi|ts|m3u8|mpd|mp3|m4a|aac|flac|ogg|opus|wav)$/i;

  function youtubeId(url) {
    const m = /(?:youtu\.be\/|youtube(?:-nocookie)?\.com\/(?:watch\?(?:.*&)?v=|shorts\/|live\/|embed\/|v\/))([\w-]{11})/.exec(url);
    return m && m[1];
  }
  // "youtu.be/abc" -> "https://youtu.be/abc"
  function fullUrl(raw) {
    let url = String(raw || "").trim();
    if (url && !/^[a-z][\w+.-]*:\/\//i.test(url) && /^[\w-]+(\.[\w-]+)+(\/|$)/.test(url)) url = "https://" + url;
    return url;
  }
  function platformOf(raw) {
    let host;
    try { host = new URL(fullUrl(raw)).hostname.toLowerCase(); } catch { return null; }
    return PLATFORMS.find((p) => p.hosts.some((h) => host === h || host.endsWith("." + h))) || null;
  }

  // What Kodi should open for a link: { file, what } (what: "the TikTok link"…),
  // or { error } saying why it can't. `addons` says which helpers the TV has:
  // { [LINK_ADDON]: true, [SC_ADDON]: false }; without Play Link, links go
  // straight to Kodi.
  function target(raw, addons = {}) {
    const url = fullUrl(raw);
    if (!/^https?:\/\//i.test(url)) return { error: "That doesn't look like a link. Paste the whole address." };
    const p = platformOf(url), id = youtubeId(url);
    if (id) return { file: "plugin://plugin.video.youtube/play/?video_id=" + id, what: "the YouTube video", url };
    if (p && p.connect) return { error: "Play Spotify from the Spotify app", platform: p };
    if (p && p.id === "youtube") return { error: "That's not a YouTube video link" };
    let path = "";
    try { path = new URL(url).pathname; } catch { return { error: "That doesn't look like a link. Paste the whole address." }; }
    if (MEDIA.test(path) || !addons[LINK_ADDON]) return { file: url, what: "the link", url };
    if (p && p.id === "soundcloud" && addons[SC_ADDON]) {
      return { file: "plugin://plugin.audio.soundcloud/play/?url=" + encodeURIComponent(url), what: "the SoundCloud track", url };
    }
    return { file: `plugin://${LINK_ADDON}/?url=` + encodeURIComponent(url), what: p ? `the ${p.name} link` : "the link", url };
  }

  // The links in a bit of text (a chat message): with https://, or a known
  // platform's address without it (youtu.be/…). Trailing punctuation stays out.
  function find(text) {
    const out = [];
    for (let word of String(text || "").split(/\s+/)) {
      word = word.replace(/^[(<"'«]+/, "").replace(/[)\]>.,;:!?"'»…]+$/, "");
      if (!word || word.length > 2000) continue;
      if (/^https?:\/\/[^/\s]+\.[^/\s]+/i.test(word) || (/^[\w-]+(\.[\w-]+)+\//.test(word) && platformOf(word))) {
        if (!out.includes(word)) out.push(word);
      }
    }
    return out;
  }

  return { LINK_ADDON, SC_ADDON, PLATFORMS, MEDIA, youtubeId, fullUrl, platformOf, target, find };
})();
