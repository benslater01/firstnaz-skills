"""Post APPROVED vertical videos from Ben's Mac: Facebook Reel, Instagram Reel, YouTube Short.
Run through the `edit` wrapper:

  ./edit post check                                   confirm both logins work (posts nothing)
  ./edit post youtube-login <client_secret.json>      one time: sign in to the FirstNaz YouTube channel
  ./edit post reel PROJECT SLUG --caption-file F [--when ISO] [--fb-only|--ig-only] [--yes]
      Facebook Reel (scheduled when --when is given, or now) and Instagram Reel (now only:
      Meta can't schedule Instagram, so with --when it does Facebook only; run --ig-only at the time).
  ./edit post short PROJECT SLUG --title "..." --description-file F [--when ISO] [--yes]
      YouTube Short (public now, or scheduled with --when).
  ./edit post analytics [--days 28]
      Read-only YouTube Studio numbers: views, watch time, subscribers, Shorts vs videos vs
      livestreams, subscribers vs not, traffic sources, top videos. Needs the YouTube Analytics
      API enabled in the Google Cloud project and a fresh youtube-login (adds the permission).

The video is PROJECT/out/short-SLUG.mp4. Nothing is sent without --yes (it prints what it
would do). Only post what Ben approved.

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
            return r.headers, (json.loads(txt) if txt.strip()[:1] in "{[" else txt)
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
def meta_page():
    tok = kc_get(KC_META) or sys.exit(
        "No Meta token in the Keychain. Run:\n  security add-generic-password -U -s firstnaz-meta-token -a firstnaz -w\nand paste the token when asked.")
    q = urllib.parse.urlencode({"fields": "id,name,access_token,instagram_business_account{id,username}", "access_token": tok})
    _, r = http("GET", f"{GRAPH}/me/accounts?{q}")
    if not r.get("data"):
        sys.exit("The Meta token can't see the FirstNaz Page.")
    return r["data"][0]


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


def ig_reel(pg, path, caption):
    acct = pg.get("instagram_business_account") or sys.exit("No Instagram account linked to the Page.")
    t, ig = pg["access_token"], acct["id"]
    _, r = http("POST", f"{GRAPH}/{ig}/media", {"media_type": "REELS", "upload_type": "resumable", "caption": caption,
                                                "share_to_feed": "true", "access_token": t})
    cid = r["id"]
    rupload(r.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{GV}/{cid}", t, path)
    for _ in range(60):
        _, s = http("GET", f"{GRAPH}/{cid}?" + urllib.parse.urlencode({"fields": "status_code,status", "access_token": t}))
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            sys.exit(f"Instagram couldn't process the video: {s}")
        time.sleep(10)
    else:
        sys.exit("Instagram is still processing after 10 minutes. Nothing was published; try --ig-only again later.")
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


def yt_short(path, title, desc, when):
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
    _, s = http("GET", f"https://www.googleapis.com/youtube/v3/videos?part=status&id={vid}", headers={"Authorization": f"Bearer {tok}"})
    st = (s.get("items") or [{}])[0].get("status", {})
    print(f"YouTube Short uploaded: https://youtube.com/shorts/{vid}  privacy={st.get('privacyStatus')} publishAt={st.get('publishAt')}")
    if not when and st.get("privacyStatus") != "public":
        print("  ! YouTube kept it private. Google locks uploads from unverified API projects to private until the project passes\n"
              "    YouTube's API audit. Ben can switch it to Public in the YouTube Studio app (one tap) until then.")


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
    if cmd == "check":
        pg = meta_page()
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
            pg = meta_page()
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
            print(f"YouTube Short {path.name} ({mb:.0f} MB) | {'scheduled ' + when.isoformat() if when else 'public now'}\nTitle: {title}\n---\n{desc}\n---")
            if not yes:
                return print("Dry run. Add --yes to upload.")
            yt_short(path, title, desc, when)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:], Path(os.environ.get("FIRSTNAZ_VIDEO_ROOT", ".")).expanduser())
