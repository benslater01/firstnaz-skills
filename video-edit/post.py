"""Post APPROVED vertical videos from Ben's Mac: Facebook Reel, Instagram Reel, YouTube Short.
Run through the `edit` wrapper:

  ./edit post check                                   confirm both logins work (posts nothing)
  ./edit post youtube-login <client_secret.json>      one time: sign in to the FirstNaz YouTube channel
  ./edit post reel PROJECT SLUG --caption-file F [--when ISO] [--fb-only|--ig-only] [--yes]
      Facebook Reel (scheduled when --when is given, or now) and Instagram Reel (now only:
      Meta can't schedule Instagram, so with --when it does Facebook only; run --ig-only at the time).
  ./edit post short PROJECT SLUG --title "..." --description-file F [--when ISO] [--thumbnail IMG] [--yes]
      YouTube Short (public now, or scheduled with --when). --thumbnail: custom cover (JPG/PNG, under 2 MB;
      the channel must be phone-verified for custom thumbnails).
  ./edit post analytics [--days 28]
      Read-only YouTube Studio numbers: views, watch time, subscribers, Shorts vs videos vs
      livestreams, subscribers vs not, traffic sources, top videos. Needs the YouTube Analytics
      API enabled in the Google Cloud project and a fresh youtube-login (adds the permission).

The video is PROJECT/out/short-SLUG.mp4. Nothing is sent without --yes (it prints what it
would do). Only post what Ben approved. Meta commands take --page lex for the Lexington
campus accounts (default --page mv, Mount Vernon). YouTube is the one FirstNaz channel.

Keys live in the macOS Keychain, never in files or chat:
  firstnaz-meta-token   Meta System User token. Ben adds it with:
                        security add-generic-password -U -s firstnaz-meta-token -a firstnaz -w
                        (it asks him to paste the token)
  firstnaz-youtube      saved by `youtube-login`
Standard library only.
"""
from http.server import BaseHTTPRequestHandler, HTTPServer
import base64, hashlib, json, os, secrets, shutil, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, webbrowser
from datetime import datetime, timezone
from pathlib import Path

GV = "v24.0"
GRAPH = f"https://graph.facebook.com/{GV}"
KC_META, KC_YT = "firstnaz-meta-token", "firstnaz-youtube"
YT_SCOPES = ("https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly "
             "https://www.googleapis.com/auth/yt-analytics.readonly")


# ---------- helpers ----------
def kc_get(service):
    if not shutil.which("security"):
        sys.exit("Posting runs on Ben's Mac (it reads keys from the macOS Keychain).")
    r = subprocess.run(["security", "find-generic-password", "-s", service, "-w"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def kc_set(service, value):
    subprocess.run(["security", "add-generic-password", "-U", "-s", service, "-a", "firstnaz", "-w", value], check=True)


def http(method, url, data=None, headers=None, raw=None, json_body=False):
    h = dict(headers or {})
    body = raw
    if data is not None:
        if json_body:
            body = json.dumps(data).encode(); h.setdefault("Content-Type", "application/json; charset=UTF-8")
        else:
            body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            txt = r.read().decode(errors="replace")
            # empty bodies (e.g. YouTube's resumable-upload start) are not JSON: "" is "in" any string
            return r.headers, (json.loads(txt) if txt.strip() and txt.strip()[0] in "{[" else txt)
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {url.split('?')[0]} failed ({e.code}): {e.read().decode(errors='replace')[:600]}")


def video_path(root, project, slug):
    p = Path(project).expanduser()
    if not p.is_absolute() and not p.exists():
        p = root / "projects" / project
    f = p / "out" / f"short-{slug}.mp4"
    if not f.exists():
        sys.exit(f"Not found: {f}. Render it first: ./edit render {project} --short {slug}")
    return f


def parse_when(s):
    if not s:
        return None
    w = datetime.fromisoformat(s)
    if w.tzinfo is None:
        sys.exit("--when needs a timezone, e.g. 2026-12-10T18:30-05:00")
    if (w - datetime.now(timezone.utc)).total_seconds() < 900:
        sys.exit("--when must be at least 15 minutes from now.")
    return w


def opt(args, name, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


# ---------- Meta ----------
MV_PAGE = "102035151530396"  # Mount Vernon FirstNaz (default)


def meta_page(want="mv"):
    tok = kc_get(KC_META) or sys.exit(
        "No Meta token in the Keychain. Run:\n  security add-generic-password -U -s firstnaz-meta-token -a firstnaz -w\nand paste the token when asked.")
    q = urllib.parse.urlencode({"fields": "id,name,access_token,instagram_business_account{id,username}", "access_token": tok})
    _, r = http("GET", f"{GRAPH}/me/accounts?{q}")
    pages = r.get("data") or sys.exit("The Meta token can't see the FirstNaz Page.")
    want = (want or "mv").lower()
    hits = ([p for p in pages if p["id"] == MV_PAGE] if want == "mv" else
            [p for p in pages if "lexington" in p.get("name", "").lower()] if want == "lex" else
            [p for p in pages if p["id"] == want])
    if len(hits) != 1:
        sys.exit(f"--page {want} matched {len(hits)} Pages. Visible: " + ", ".join(f"{p['name']} ({p['id']})" for p in pages))
    return hits[0]


def rupload(url, token, path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        return http("POST", url, raw=f.read(), headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)})[1]


def fb_reel(pg, path, caption, when):
    t, pid = pg["access_token"], pg["id"]
    _, r = http("POST", f"{GRAPH}/{pid}/video_reels", {"upload_phase": "start", "access_token": t})
    vid = r["video_id"]
    rupload(f"https://rupload.facebook.com/video-upload/{GV}/{vid}", t, path)
    fin = {"upload_phase": "finish", "video_id": vid, "description": caption, "access_token": t}
    if when:
        fin.update(video_state="SCHEDULED", scheduled_publish_time=str(int(when.timestamp())))
    else:
        fin["video_state"] = "PUBLISHED"
    _, r = http("POST", f"{GRAPH}/{pid}/video_reels", fin)
    print(f"Facebook Reel {'scheduled for ' + when.isoformat() if when else 'published'}: video {vid} {json.dumps(r)}")


def ig_upload(uri, token, path, tries=3):
    """Send the video to an Instagram container's rupload uri. Returns True once the upload server says OK.

    Instagram's upload server checks the whole video before it answers and gives up after ~32 s, so Reels
    longer than ~30 s often get 400 ProcessingFailedError ("retriable": false, despite the label). Posting the
    same file to the same uri again often answers in a few seconds with success (tested 2026-12-08 on a 58 s
    short: 35 s fail, then 3 s OK), but sometimes a container never takes it; ig_reel then starts a new one.
    """
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        body = f.read()
    hdrs = {"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size), "Content-Type": "application/octet-stream"}
    for n in range(1, tries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(uri, data=body, headers=hdrs, method="POST"), timeout=900):
                return True
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            if e.code != 400 or "ProcessingFailedError" not in msg:
                sys.exit(f"Instagram upload failed ({e.code}): {msg}")
            print(f"  Instagram's upload server timed out checking the video (try {n}/{tries}).")
            time.sleep(5 * n)
    return False


def ig_status(cid, t):
    _, s = http("GET", f"{GRAPH}/{cid}?" + urllib.parse.urlencode({"fields": "status_code,status", "access_token": t}))
    return s.get("status_code"), s


def ig_reel(pg, path, caption, containers=3):
    acct = pg.get("instagram_business_account") or sys.exit("No Instagram account linked to the Page.")
    t, ig = pg["access_token"], acct["id"]
    cid = None
    for c in range(1, containers + 1):
        _, r = http("POST", f"{GRAPH}/{ig}/media", {"media_type": "REELS", "upload_type": "resumable", "caption": caption,
                                                    "share_to_feed": "true", "access_token": t})
        cid = r["id"]
        ok = ig_upload(r.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{GV}/{cid}", t, path)
        # An accepted upload gets 10 minutes to process. A refused one occasionally finishes anyway, but usually
        # sits at IN_PROGRESS forever, so give it one minute and then start over with a new container.
        for _ in range(60 if ok else 6):
            code, s = ig_status(cid, t)
            if code == "FINISHED":
                break
            if code in ("ERROR", "EXPIRED"):
                if ok:
                    sys.exit(f"Instagram couldn't process the video: {s}")
                break
            time.sleep(10)
        else:
            if ok:
                sys.exit("Instagram is still processing after 10 minutes. Nothing was published; try --ig-only again later.")
        if code == "FINISHED":
            break
        if c < containers:
            print(f"  Instagram didn't take the upload; starting over with a new container ({c + 1}/{containers})...")
    else:
        sys.exit("Instagram's upload server kept refusing the video (its ~30 s check timeout). Nothing was published;\n"
                 "try --ig-only again in a few minutes, or post it from the Instagram app.")
    _, r = http("POST", f"{GRAPH}/{ig}/media_publish", {"creation_id": cid, "access_token": t})
    _, m = http("GET", f"{GRAPH}/{r['id']}?" + urllib.parse.urlencode({"fields": "permalink", "access_token": t}))
    print(f"Instagram Reel published: {m.get('permalink')}")


# ---------- YouTube ----------
def yt_login(client_file):
    c = json.load(open(Path(client_file).expanduser()))
    c = c.get("installed") or c.get("web") or sys.exit("That isn't an OAuth client file from Google Cloud.")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state, got = secrets.token_urlsafe(16), {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers()
            self.wfile.write(b"<p>Signed in. You can close this tab and go back to Claude.</p>")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": YT_SCOPES,
        "access_type": "offline", "prompt": "consent", "code_challenge": challenge, "code_challenge_method": "S256", "state": state})
    print("Opening Google sign-in. Pick the account (and channel) that manages Mount Vernon FirstNaz.\nIf no browser opens, visit:\n" + url)
    webbrowser.open(url)
    while "code" not in got and "error" not in got:
        srv.handle_request()
    if got.get("error") or got.get("state") != state:
        sys.exit(f"Sign-in didn't finish: {got.get('error', 'state mismatch')}")
    _, tok = http("POST", "https://oauth2.googleapis.com/token", {
        "code": got["code"], "client_id": c["client_id"], "client_secret": c.get("client_secret", ""),
        "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier})
    if "refresh_token" not in tok:
        sys.exit("Google didn't return a refresh token. Remove the app's access at myaccount.google.com/permissions and try again.")
    kc_set(KC_YT, json.dumps({"client_id": c["client_id"], "client_secret": c.get("client_secret", ""), "refresh_token": tok["refresh_token"]}))
    print("Saved to Keychain.")
    yt_check()


def yt_token():
    s = kc_get(KC_YT) or sys.exit("Not signed in to YouTube. Run: ./edit post youtube-login <client_secret.json>")
    c = json.loads(s)
    _, r = http("POST", "https://oauth2.googleapis.com/token", {
        "client_id": c["client_id"], "client_secret": c["client_secret"], "refresh_token": c["refresh_token"], "grant_type": "refresh_token"})
    return r["access_token"]


def yt_check():
    _, r = http("GET", "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", headers={"Authorization": f"Bearer {yt_token()}"})
    names = [i["snippet"]["title"] for i in r.get("items", [])]
    print(f"YouTube channel: {', '.join(names) or 'none found'}")
    if not any("firstnaz" in n.lower().replace(" ", "") for n in names):
        print("  ! That doesn't look like the FirstNaz channel. Run youtube-login again and pick the FirstNaz channel.")


def yt_short(path, title, desc, when, thumb=None):
    tok = yt_token()
    size = os.path.getsize(path)
    status = {"privacyStatus": "private" if when else "public", "selfDeclaredMadeForKids": False}
    if when:
        status["publishAt"] = when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    meta = {"snippet": {"title": title, "description": desc, "categoryId": "29"}, "status": status}
    hdrs, _ = http("POST", "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                   data=meta, json_body=True, headers={"Authorization": f"Bearer {tok}", "X-Upload-Content-Type": "video/mp4",
                                                       "X-Upload-Content-Length": str(size)})
    with open(path, "rb") as f:
        _, r = http("PUT", hdrs["Location"], raw=f.read(), headers={"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4"})
    vid = r["id"]
    print(f"YouTube Short uploaded: https://youtube.com/shorts/{vid} (waiting for YouTube to process it...)")
    # A healthy short processes in well under a minute. On 2026-12-07 one (le-9aVq0bKM) stalled in "processing"
    # for 20+ hours while a private copy of the same file went through in ~30 s, so a stall is YouTube's side;
    # say so now instead of reporting success.
    st, proc = {}, None
    for _ in range(40):
        _, s = http("GET", f"https://www.googleapis.com/youtube/v3/videos?part=status,processingDetails&id={vid}",
                    headers={"Authorization": f"Bearer {tok}"})
        it = (s.get("items") or [{}])[0]
        st, pd = it.get("status", {}), it.get("processingDetails", {})
        proc = pd.get("processingStatus")
        if proc in ("succeeded", "failed", "terminated"):
            break
        time.sleep(15)
    print(f"  processing={proc} privacy={st.get('privacyStatus')} publishAt={st.get('publishAt')}")
    if proc in ("failed", "terminated") or st.get("uploadStatus") in ("failed", "rejected"):
        print(f"  ! YouTube rejected the video: {st.get('failureReason') or st.get('rejectionReason') or proc}")
    elif proc != "succeeded":
        print("  ! Still processing after 10 minutes. If YouTube Studio still shows it processing in an hour, it's stuck on\n"
              "    YouTube's side: delete it in Studio and run this command again (the file itself is fine).")
    if not when and st.get("privacyStatus") != "public":
        print("  ! YouTube kept it private. Google locks uploads from unverified API projects to private until the project passes\n"
              "    YouTube's API audit. Ben can switch it to Public in the YouTube Studio app (one tap) until then.")
    if thumb:
        ctype = "image/png" if thumb.suffix.lower() == ".png" else "image/jpeg"
        http("POST", f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
             raw=thumb.read_bytes(), headers={"Authorization": f"Bearer {tok}", "Content-Type": ctype})
        print(f"  thumbnail set from {thumb.name} (YouTube shows it on the channel, search and the watch page;"
              " the Shorts feed may still show a frame)")


def yt_analytics(days):
    """Read-only YouTube Studio numbers for the last N days (YouTube's data runs ~2 days behind)."""
    tok = yt_token()
    end = datetime.now(timezone.utc).date()
    start = end.fromordinal(end.toordinal() - days)

    def report(metrics, dims=None, sort=None, maxr=None):
        q = {"ids": "channel==MINE", "startDate": str(start), "endDate": str(end), "metrics": metrics}
        if dims:
            q["dimensions"] = dims
        if sort:
            q["sort"] = sort
        if maxr:
            q["maxResults"] = maxr
        try:
            _, r = http("GET", "https://youtubeanalytics.googleapis.com/v2/reports?" + urllib.parse.urlencode(q),
                        headers={"Authorization": f"Bearer {tok}"})
        except SystemExit as e:
            if "403" in str(e) or "insufficient" in str(e).lower():
                sys.exit("YouTube Analytics isn't allowed yet. In Google Cloud, enable \"YouTube Analytics API\" for this\n"
                         "project, then run ./edit post youtube-login <client_secret.json> again to add the analytics permission.")
            raise
        cols = [c["name"] for c in r.get("columnHeaders", [])]
        return [dict(zip(cols, row)) for row in r.get("rows", [])]

    def mmss(s):
        s = int(s or 0)
        return f"{s // 60}:{s % 60:02d}"

    print(f"YouTube Studio, {start} to {end} ({days} days; the last ~2 days may be incomplete)\n")
    t = report("views,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost")
    if t:
        t = t[0]
        print(f"Channel: {t['views']} views | {t['estimatedMinutesWatched']} minutes watched | avg view {mmss(t['averageViewDuration'])}"
              f" | subscribers +{t['subscribersGained']} / -{t['subscribersLost']}\n")
    print("By type (views | avg view | subscribers gained):")
    for r in report("views,averageViewDuration,subscribersGained", "creatorContentType", "-views"):
        print(f"  {r['creatorContentType']:<20} {r['views']:>7} | {mmss(r['averageViewDuration'])} | +{r['subscribersGained']}")
    print("\nSubscribers vs not (views):")
    for r in report("views", "subscribedStatus"):
        print(f"  {r['subscribedStatus']:<20} {r['views']:>7}")
    print("\nWhere views come from:")
    for r in report("views", "insightTrafficSourceType", "-views"):
        print(f"  {r['insightTrafficSourceType']:<20} {r['views']:>7}")
    top = report("views,averageViewDuration,averageViewPercentage,subscribersGained", "video", "-views", 15)
    titles = {}
    if top:
        ids = ",".join(r["video"] for r in top)
        _, v = http("GET", f"https://www.googleapis.com/youtube/v3/videos?part=snippet&id={ids}", headers={"Authorization": f"Bearer {tok}"})
        titles = {i["id"]: (i["snippet"]["title"], i["snippet"]["publishedAt"][:10]) for i in v.get("items", [])}
    print("\nTop videos (views | avg view | % watched | subs gained):")
    for r in top:
        title, pub = titles.get(r["video"], (r["video"], ""))
        print(f"  {pub} {title[:55]:<55} {r['views']:>6} | {mmss(r['averageViewDuration'])} | {r['averageViewPercentage']:.0f}% | +{r['subscribersGained']}")


# ---------- CLI ----------
def main(args, root):
    if not args or args[0] in ("-h", "--help"):
        sys.exit(__doc__)
    cmd, yes = args[0], "--yes" in args
    which = opt(args, "--page", "mv")
    if cmd == "check":
        pg = meta_page(which)
        print(f"Meta: Page {pg['name']}, Instagram @{(pg.get('instagram_business_account') or {}).get('username', 'not linked')}")
        yt_check()
    elif cmd == "analytics":
        yt_analytics(int(opt(args, "--days") or 28))
    elif cmd == "youtube-login":
        yt_login(args[1] if len(args) > 1 else sys.exit("youtube-login needs the client_secret.json path"))
    elif cmd in ("reel", "short"):
        if len(args) < 3:
            sys.exit(__doc__)
        path = video_path(root, args[1], args[2])
        when = parse_when(opt(args, "--when"))
        mb = os.path.getsize(path) / 1e6
        if cmd == "reel":
            cap = Path(opt(args, "--caption-file") or sys.exit("Need --caption-file")).read_text().strip()
            if "—" in cap:
                sys.exit("Caption has an em dash. Fix it first.")
            fb = "--ig-only" not in args
            ig = "--fb-only" not in args and not when
            print(f"Reel {path.name} ({mb:.0f} MB) | Facebook: {'scheduled ' + when.isoformat() if fb and when else 'now' if fb else 'skip'}"
                  f" | Instagram: {'now' if ig else 'skip' + (' (no Instagram scheduling; run --ig-only at the time)' if when and '--fb-only' not in args else '')}\n---\n{cap}\n---")
            if not yes:
                return print("Dry run. Add --yes to post.")
            pg = meta_page(which)
            print(f"Posting to Page {pg['name']}")
            if fb:
                fb_reel(pg, path, cap, when)
            if ig:
                ig_reel(pg, path, cap)
        else:
            title = opt(args, "--title") or sys.exit("Need --title")
            desc = Path(opt(args, "--description-file") or sys.exit("Need --description-file")).read_text().strip()
            if len(title) > 100:
                sys.exit("YouTube titles max out at 100 characters.")
            if "—" in title + desc:
                sys.exit("Title or description has an em dash. Fix it first.")
            thumb = Path(opt(args, "--thumbnail")) if opt(args, "--thumbnail") else None
            if thumb and (not thumb.exists() or thumb.stat().st_size > 2_000_000):
                sys.exit(f"Thumbnail missing or over 2 MB: {thumb}")
            print(f"YouTube Short {path.name} ({mb:.0f} MB) | {'scheduled ' + when.isoformat() if when else 'public now'}"
                  f"{' | thumbnail ' + thumb.name if thumb else ''}\nTitle: {title}\n---\n{desc}\n---")
            if not yes:
                return print("Dry run. Add --yes to upload.")
            yt_short(path, title, desc, when, thumb)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:], Path(os.environ.get("FIRSTNAZ_VIDEO_ROOT", ".")).expanduser())
