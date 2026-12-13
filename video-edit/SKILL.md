---
name: video-edit
description: Edit FirstNaz talking-head videos from raw camera files on Ben's external drive. Syncs two angles to the lav audio, matches color, cuts on the transcript, works in b-roll, adds ducked royalty-free music, logo intro/outro, name labels and captions, and renders a 1080p MP4 plus an optional vertical short with captions. Runs on Ben's Mac with free local tools.
---

# Video Edit

Ben drops raw camera files in a project folder, gives some creative direction, and gets back a finished MP4. Most projects: two angles of a person talking, audio from a lav on one camera, simple color matching, music underneath. Sometimes b-roll. Often a vertical short with captions for socials.

**Everything heavy runs locally on Ben's Mac with free tools** (ffmpeg, numpy, Whisper). Claude never looks at video. Claude reads a text transcript, writes a small `plan.json`, and looks at one contact-sheet image. That keeps each edit to a few cents of Claude usage, and footage never leaves the Mac.

**This repo is public.** Footage, music files and transcripts stay on Ben's external drive. Never commit them.

## Where it runs

On the Mac. All project files live on Ben's **external drive**, in `/Volumes/<drive>/FirstNaz Video` (made by `setup-mac.sh`). The tools live on the internal disk in `~/.firstnaz-video` (Python env + a clone of this repo). Either:
- Claude desktop app, a Claude Code session opened on the drive's `FirstNaz Video` folder, or
- a cloud session connected to that folder through Remote Control (Claude desktop app: Settings, Claude Code, Remote Control).

If this session is in the cloud and not attached, use `list_computer_folders` / `request_computer_folder` to attach "FirstNaz Video". Don't try to pull footage into the cloud. If the folder shows offline or `edit` says the drive isn't found, ask Ben to plug in the drive (and open the Claude app); don't fall back to another location.

Run the tool as `./edit <command>` from the drive's `FirstNaz Video` folder. The wrapper points the tool at its own folder, so it keeps working if the drive is renamed. In this repo it's `python3 video-edit/edit.py` (data root from `FIRSTNAZ_VIDEO_ROOT`, else `config.json` `root`).

Drive notes: renders write big temporary files to `work/` on the drive (roughly the size of the finished video, deleted after a final render). Check free space with `df -h .` before a long render. macOS `._` files on exFAT drives are ignored (and temp-folder cleanup tolerates them). The `edit` wrapper puts Homebrew's `ffmpeg-full` first on PATH: plain `ffmpeg` has no drawtext/libass, so outro text, name labels and captions would fail.

```
/Volumes/<drive>/FirstNaz Video/
  edit                      wrapper script
  music/library.json        royalty-free tracks + tags
  projects/<name>/
    brief.md                Ben's creative direction
    raw/                    camera files
    broll/                  b-roll clips and photos (optional)
    work/                   inventory, transcript, plan.json, stills.jpg
    out/                    main.mp4, short.mp4, *_preview.mp4
```

## Workflow

Keep chat short. Ben reads previews, not essays.

1. **Set up the project.** `./edit new 2026-12-06-jane-testimony` (date + short slug), or use the folder Ben made. Read `brief.md`. If Ben gave direction in chat instead, write it into `brief.md` so it's kept with the project. Ask only what really blocks you (usually nothing: defaults are below).
2. **Inventory.** `./edit probe <project>`. It lists every file and scores audio clarity; the highest score is the lav camera. Write `work/plan.json` with the `angles` block (below). Name the lav camera's angle `A` and make it `master`. Several files from one camera that are chunks of one recording go in order in its `files` list. If a camera was stopped and restarted mid-shoot, tell Ben: v1 handles one continuous take per angle.
3. **Sync.** `./edit sync <project>`. Writes each angle's `offset`. Confidence under 15 means look closer (stills at a clap or hard consonant).
4. **Transcribe.** `./edit transcribe <project>`. Read `work/transcript.txt` (this is the main thing you read; it's cheap).
5. **Color.** `./edit color <project>`, then `./edit stills <project> 40 120` and look at `work/stills.jpg` once. If the graded B angle still looks off, nudge `angles.B.adjust`. If the brief asks for a look ("warmer"), put it in `look`. Simple adjustments only.
6. **Plan the edit** in `plan.json` `main` (and `short` if wanted). Rules below. Then `./edit check <project>`.
7. **Preview and approve.** `./edit render <project> --preview` (and `--short --preview`). Send Ben a short plan: length, what was cut, b-roll spots, music track, then the preview path(s). Wait for his go on the cut. Music is Claude's call, not a question.
8. **Final.** `./edit render <project>` and `./edit render <project> --short`. Tell Ben the `out/` paths. If the track needs attribution, the render writes `out/music-credit.txt`: remind him to paste it in the YouTube description.
9. Revisions: change `plan.json`, re-render. Don't redo sync/transcribe.

## Editing rules

**Cuts (main).**
- Trim dead air before the first word and after the last (keep ~0.3s of breath on each side).
- Cut flubs, false starts, retakes ("let me try that again"), long ums, and gaps over ~1.5s. When Ben did a line twice, keep the better (usually the last) take.
- Cut between words, using transcript times. Start a segment ~0.1s before a word and end ~0.15s after.
- Respect the target length. If it's way over, cut tangents and repeats, never the point of the story. Tell Ben what you cut.

**Angle switching.**
- Every cut that jumps in time must change angle, punch in (`zoom`), or be covered by b-roll. That hides the jump. `check` warns about bare jump cuts.
- Within continuous speech, switch at sentence or thought boundaries, roughly every 8 to 20 seconds. Vary the rhythm. Favor the angle with better eye line (usually the front/tight one) about 60% of the time.
- Emotional or key lines: go tight (the closer angle or `zoom: 1.2`).
- Punch-ins are a free third angle when a source is 4K or wide. Keep `zoom` at 1.3 or under on 1080p sources so it stays sharp; up to 1.8 on 4K. Use `center: [x, y]` (0 to 1) to frame the face when zoomed.

**B-roll.**
- Use it when the speaker names something that's in `broll/` (the building, an event, a person), to cover a jump cut, or to give a long single-angle stretch some air. 3 to 6 seconds each. Picture only, the voice keeps playing.
- Photos get a slow push-in automatically.
- Don't cover the first few seconds of someone's face, emotional moments, or the payoff line.
- Look at a b-roll clip only if its name doesn't tell you what it is (`./edit stills` doesn't cover b-roll; grab one frame with ffmpeg if needed).

**Music.**
- **Hands-off: Ben doesn't pick music.** Default on under talking heads unless the brief says no. Decide the `mood` (hopeful, reflective, calm, warm, joyful, upbeat, somber, cinematic) and `energy` (1 calm to 5 driving) from the brief and the transcript's tone, and write `"music": {"mood": "...", "energy": N}`. The render picks the best-fitting track he hasn't heard recently, pins it in plan.json, writes `out/music-credit.txt`, and records the use. Only name a `file` if Ben asks for a specific track.
- Mention the track in the approval message in one line ("Music: Dreamer, hopeful piano"). Never ask Ben to choose. If he dislikes it, set a different mood/energy or `file` and re-render.
- If the render notes there's no track for that mood, run `./edit music fetch <mood>` (adds a few Creative Commons tracks from Openverse) and render again. Prefer curated tracks: auto-fetched ones vary in quality and Claude can't listen to them, so only fetch when the library has nothing close.
- Defaults: `gain_db: -14`, ducked under the voice so it swells in pauses, intro and outro. Raise toward -10 for upbeat recaps, drop to -18 for heavy testimony.
- Use `start` to skip a slow intro in the track.
- Only tracks whose license allows YouTube, Facebook and Instagram use.

**Intro/outro.** Logo intro (3s) and outro (4s, with "firstnaz.net") when the brief says so. Set `"outro_text": ""` in the `main`/`short` section for a logo-only outro (or any other text to replace it). Default: on for YouTube/website, off for Sunday screens and shorts.

**Name labels.** `lower_thirds` at the speaker's first on-camera moment after the intro, ~5s. Only when the brief gives the name, or Ben confirms the spelling. Never guess a spelling from the transcript.

**Captions.** `captions: true` on main when the brief asks. Always on for shorts. Check names and church words in the transcript first (Whisper mishears names): fix the words in `work/transcript.json` before rendering.

**Vertical short.**
- 30 to 60 seconds (or what the brief says). Find the strongest self-contained moment: a hook in the first 3 seconds, one clear idea, a natural ending. It can join two or three non-adjacent bits if it flows.
- Same angle rules. Use `crop_x` (0 to 1) per angle or segment to keep the face centered in the 9:16 crop: decide from the stills (0.5 is center).
- Big captions are automatic: whole phrases (up to ~8 words, wrapped to two short lines), held through brief pauses so they don't flicker card to card, with a sentence's last word kept on its line. Ben disliked 3-word cards that switched constantly. Tune per section with `caption_words` / `caption_chars`. Usually no intro; the outro is optional.

## Sermon shorts from YouTube

Turns Sunday's sermon into vertical Reels/Shorts. One angle (the livestream camera), so no sync or color step.

1. Find the sermon on youtube.com/@FirstNazMV: the newest video that does NOT start with "FirstNaz Online" is the sermon-only upload (usually Monday). If it isn't up yet, use the livestream and pass START END to download just the sermon.
2. `./edit youtube <url> sermon-<YYYY-MM-DD>` (or `... <url> sermon-<date> 0:32:10 1:05:00`). Downloads to `raw/youtube.mp4` and starts `plan.json` with angle A, `"voice": "raw"` (the board mix is already clean).
3. `./edit transcribe sermon-<date>`, then read `work/transcript.txt`.
4. Pick moments that work for someone who doesn't go to church: a real struggle named plainly, a line worth repeating, a short story, a funny moment. Each 25 to 40 seconds (a 58 s clip lost most viewers by 10 s), opening on the strongest line in the first 3 seconds with no setup, one idea, a natural ending. Skip inside jokes, church announcements, and anything that needs the rest of the sermon to make sense.
5. `./edit stills sermon-<date> <times>` and set `crop_x` per segment so the pastor stays centered in 9:16 (he moves; check each moment).
   Ben wants the crop to follow him throughout: when he walks, give the segment `"pan": [[t, cx], ...]` (master-clock seconds, every ~0.5 s) instead of a fixed `crop_x`, for a smooth follow-pan. Get his position from frames (e.g. skin-tone column centroid in the top band of the wide shot), smooth over ~1 s, and convert with `cx = (x - 0.158) / 0.684` at zoom 1. Skip stretches with burned-in lower-third graphics.
6. Write each as `plan["shorts"]["<slug>"]` (same shape as `short`: `captions: true`, `outro: false`, segments; music usually off for sermon clips). `./edit check`, then `./edit render sermon-<date> --short <slug> --preview` for each and show Ben. Final: `--short <slug>` writes `out/short-<slug>.mp4`.
7. Fix misheard names and church words in `work/transcript.json` before the final render (captions come from it).

## Posting approved shorts

Only after Ben approves the final video and its captions. `post.py` (run as `./edit post ...`) dry-runs unless `--yes`.
- `./edit post check`: confirms the Meta and YouTube logins (posts nothing). Run it first if anything fails.
- `./edit post analytics [--days 28]`: read-only YouTube Studio numbers (views, watch time, subscribers, Shorts vs videos vs livestreams, subscribers vs not, traffic sources, top 15 videos). Data runs about 2 days behind. Needs the YouTube Analytics API enabled in the Google Cloud project and one fresh `youtube-login` to add the permission.
- **Reel** (Facebook + Instagram): `./edit post reel <project> <slug> --caption-file <f> [--when <ISO>] --yes`. Facebook can be scheduled; Instagram can't, so with `--when` it does Facebook only. Come back at the time (send_later) and run `--ig-only --yes`.
- **YouTube Short**: `./edit post short <project> <slug> --title "..." --description-file <f> [--when <ISO>] --yes`. Every Reel also goes up as a Short.
- If YouTube keeps an upload private, the Google project hasn't passed YouTube's API audit yet: tell Ben to switch it to Public in the YouTube Studio app.
- Keys live in the macOS Keychain (`firstnaz-meta-token`, `firstnaz-youtube`), never in files, the repo or chat. Setup steps are at the top of `post.py`.
- Never retry a failed post more than once. Tell Ben exactly what failed.



All times are master-clock seconds, the same clock as the transcript.

```json
{
  "master": "A",
  "fps": 30,
  "angles": {
    "A": {"files": ["/Users/.../raw/C0012.MP4"], "offset": 0, "adjust": {}, "crop_x": 0.5},
    "B": {"files": ["/Users/.../raw/B001.MOV"], "offset": 2.37,
          "color_match": {"r": [1.02, -4.1], "g": [1.0, 0], "b": [0.95, 6.2]},
          "adjust": {"brightness": 0.02, "contrast": 1.0, "saturation": 1.0, "warmth": 0.1}, "crop_x": 0.45}
  },
  "look": {"warmth": 0.1, "saturation": 1.05},
  "denoise": true,
  "main": {
    "intro": true, "outro": true, "captions": false,
    "segments": [
      {"start": 3.2, "end": 18.4, "angle": "A"},
      {"start": 18.4, "end": 31.0, "angle": "B"},
      {"start": 35.6, "end": 52.1, "angle": "A", "zoom": 1.2, "center": [0.5, 0.4]}
    ],
    "broll": [
      {"file": "/Users/.../broll/exterior.mp4", "at": 40.0, "dur": 4, "src_in": 2.0},
      {"file": "/Users/.../broll/photo.jpg", "at": 47.0, "dur": 4}
    ],
    "lower_thirds": [{"at": 4.0, "dur": 5, "name": "Jane Smith", "title": "Member since 2019"}],
    "music": {"mood": "hopeful", "energy": 2, "gain_db": -14, "start": 0,
              "fade_in": 1.5, "fade_out": 3, "duck": true}
  },
  "short": {
    "captions": true, "outro": false,
    "segments": [{"start": 60.2, "end": 78.0, "angle": "B", "crop_x": 0.4}],
    "music": {"mood": "hopeful", "energy": 3, "gain_db": -12}
  }
}
```

- `fps`: 30 by default. Use `"30000/1001"` for 59.94 or 29.97 fps cameras so no frames are dropped or doubled.
- `offset`: source time = master time + offset (`sync` fills it in).
- `color_match`: per channel [gain, offset] on 0 to 255 (`color` fills it in). `adjust`/`look`: brightness -0.1 to 0.1, contrast 0.9 to 1.1, saturation 0.9 to 1.2, gamma, warmth -1 to 1. Stay subtle.
- `music`: `mood` + `energy` auto-picks; the render adds `file` (relative to `music/`) to pin it. Set `file` yourself only to force a track.
- `broll.at` must land inside a kept segment. `src_in` is where to start inside the clip.
- `speed` (segment): fast motion, e.g. `{"start": 141.0, "end": 161.6, "angle": "A", "speed": 22}`. The picture plays `speed` times faster and the segment lasts `(end - start) / speed` in the output. There's no voice under it, so the music swells. Use it for walks between interviews or locations (about 0.7 to 1.5 s each); it also hides the jump on either side. Captions, b-roll and lower thirds never land inside one.
- `color_match` / `adjust` (segment): override the angle's grade for that segment. Use them when one camera moves through mixed light (lobby run-and-gun). Measure each scene (median luma, neutral-pixel r/g and b/g), give every segment in a scene the same values, and move each scene about 70% of the way toward a shared target. `gamma` below 1 darkens and above 1 lifts.
- `rolloff` (angle): luma knee, e.g. `175`. Many cameras record super-whites (luma 235-255) that would otherwise clip to flat white. Luma above the knee eases back under 235 so walls and signs keep detail. Check with `ffmpeg ... -vf extractplanes=y` (a `format=gray` frame rescales and misleads). If more than a few percent of a bright frame sits above 235, set it.

## Output

- `out/main.mp4`: 1920x1080, H.264 CRF 18, AAC 192k, -16 LUFS (YouTube/web standard).
- `out/short.mp4`: 1080x1920, -14 LUFS, captions burned in.
- `*_preview.mp4`: 640x360 / 360x640, fast and rough. For approval only.
- Audio: high-pass at 80 Hz and light denoise on the voice (`"denoise": false` to skip), then loudness normalized.
  `"voice": "raw"` at the top of plan.json keeps the voice as recorded: no high-pass or denoise, and loudness comes from one fixed gain (measured in a first pass) plus a fast limiter on the few peaks it pushes past -1.5 dBTP. Use it when the source is already pro audio. (One-pass `loudnorm` rides the level like a compressor, which audibly changes a clean voice.)
  `"voice_file": "voice_clean.wav"` (relative to `work/`, or absolute) takes the voice from a prepared track on the master clock instead of the master camera file; video still comes from the angles. Use it when a voice needs cleanup the render can't do. Ben's rule: cleanup must never change the voice itself and must not sound AI-processed, so stick to classic filters: take the lav's main channel for both sides (the second channel is often the same mic, quieter), high-pass ~70 Hz, very narrow notches on hum (60/120/180 Hz), a light `adeclick`, and lower only the pauses (no voiced speech within ~0.25 s) by about 9 dB for breaths and clicks. Check that speech regions are unchanged before using it.
- Clipping: some cameras record the mic twice, the second channel a few dB lower as a safety track. If one channel clips, compare them (correlation ~1.0, constant gain gap): if they match, use the clean one as `voice_file` on both sides.
- Cut points: transcript word times can be off by up to ~0.5 s. Before previewing, check every cut that jumps in time against the audio level (10 ms steps): each edge should sit in real silence, with no fragment of a neighboring word.

## Music library

`FirstNaz Video/music/` on the drive. It manages itself (`music.py`):
- `./edit music seed`: setup runs this. Downloads a curated starter set of Kevin MacLeod tracks (incompetech.com, CC BY 4.0), pre-tagged by mood and energy. Professional quality, fine on YouTube, Facebook and Instagram with the credit line in the description (the render writes it to `out/music-credit.txt`). Titles that fail to download are skipped.
- `./edit music fetch MOOD [N]`: grows the library from Openverse, CC0 and CC BY only (no NonCommercial or NoDerivatives), 1.5 to 10 minutes, with a loudness check so wildly dynamic tracks aren't used as beds.
- `./edit music`: list tracks and how often each was used.
- `./edit music scan`: if Ben ever drops in his own tracks (e.g. from Pixabay Music or the YouTube Audio Library), this adds them; tag their mood/energy in `library.json`.

When a video is posted with a CC BY track, the credit line must go in the description. Remind Ben in the final message (paste it inline, it's short).

Worship songs are not royalty free. CCLI streaming licenses cover live services, not edited videos with recorded tracks. Don't use them as beds.

## Setup (once, on the Mac)

With the drive plugged in, in Terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/benslater01/firstnaz-skills/main/video-edit/setup-mac.sh | bash
```

It finds the external drive itself (asks which one if several are plugged in). To force a location, add `-s "/Volumes/DRIVE NAME"` after `bash`.

Installs ffmpeg and Python via Homebrew, makes a private Python env with numpy, mlx-whisper and yt-dlp in `~/.firstnaz-video`, downloads the Whisper model (~1.5 GB, one time), clones this repo there, and makes `FirstNaz Video/` (projects, music, the `edit` wrapper) on the drive. Also seeds the music library. Re-run it to update the tools. Then add the drive's `FirstNaz Video` folder as a Remote Control folder in the Claude desktop app to run edits from a cloud session or phone.

## Defaults when the brief is silent

1080p main, music on (ducked), no captions on main, no names, intro/outro on for YouTube, short only if asked, target length: as tight as the content allows with no lost meaning.
