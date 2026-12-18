#!/usr/bin/env python3
"""Schedule or publish APPROVED FirstNaz posts through Meta's Graph API.
Run this only after Ben approved the exact post in the Claude session.

  python3 publish.py fb --caption-file cap.txt --when 2026-12-04T18:30-05:00 A-1.jpg [A-2.jpg ...]
      Schedules a Facebook post (1 photo, or several as one post) for --when
      (10 minutes to 30 days ahead). It sits in Meta Business Suite's planner,
      where Ben can still edit or delete it. Add --now to publish immediately instead.

  python3 publish.py ig --caption-file cap.txt A-1.jpg [A-2.jpg ...]
      Publishes to Instagram NOW (Meta's API has no Instagram drafts or scheduling).
      1 photo = single post, 2 to 10 = carousel. Run it at the approved time.

  python3 publish.py scheduled          # list Facebook posts waiting in the planner
  python3 publish.py cancel <post id>   # delete a scheduled Facebook post

Add --page lex to post to the Lexington campus accounts (default --page mv is Mount Vernon).
Every command except `scheduled` needs --yes (without it, it only prints what it would do).
Photos must be real FirstNaz photos cropped with photos.py. Auth: the proxy adds the
System User token for graph.facebook.com (META_TOKEN overrides outside the cloud env).
"""
import argparse, json, mimetypes, os, sys, time, urllib.error, urllib.parse, urllib.request, uuid
from datetime import datetime, timezone

BASE = f"https://graph.facebook.com/{os.environ.get('META_GRAPH_VERSION', 'v24.0')}"
TOKEN = os.environ.get("META_TOKEN", "proxy-injected")


def call(method, path, token=None, fields=None, files=None):
    fields = dict(fields or {})
    if token:
        fields["access_token"] = token
    headers = {"Authorization": f"Bearer {TOKEN}"}
    url, data = f"{BASE}/{path}", None
    if method == "GET":
        url += "?" + urllib.parse.urlencode(fields)
    elif files:
        b = uuid.uuid4().hex
        parts = []
        for k, v in fields.items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, p in files.items():
            ctype = mimetypes.guess_type(p)[0] or "application/octet-stream"
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{os.path.basename(p)}"\r\n'
                         f"Content-Type: {ctype}\r\n\r\n".encode() + open(p, "rb").read() + b"\r\n")
        data = b"".join(parts) + f"--{b}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={b}"
    else:
        data = urllib.parse.urlencode(fields).encode()
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers, method=method), timeout=120))
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            msg = json.loads(body)["error"]["message"]
        except Exception:
            msg = body[:300]
        sys.exit(f"Meta API error {e.code} on {path}: {msg}")


MV_PAGE = "102035151530396"  # Mount Vernon FirstNaz (default)


def pick_page(pages, want):
    """want: "mv" (default), "lex", or a Page id. Never guesses: exits unless exactly one Page matches."""
    want = (want or "mv").lower()
    if want == "mv":
        hits = [p for p in pages if p["id"] == MV_PAGE]
    elif want == "lex":
        hits = [p for p in pages if "lexington" in p.get("name", "").lower()]
    else:
        hits = [p for p in pages if p["id"] == want]
    if len(hits) != 1:
        names = ", ".join(f"{p['name']} ({p['id']})" for p in pages) or "none"
        sys.exit(f"--page {want} matched {len(hits)} Pages. Pages this token can see: {names}")
    return hits[0]


def page(want=None):
    pages = call("GET", "me/accounts", fields={"fields": "id,name,access_token,instagram_business_account{id,username}"}).get("data", [])
    if not pages:
        sys.exit("No Facebook Page visible to this token.")
    return pick_page(pages, want)


def check_photos(paths):
    for p in paths:
        if not os.path.isfile(p):
            sys.exit(f"Missing photo: {p}")
        if os.path.getsize(p) > 8 * 1024 * 1024:
            sys.exit(f"{p} is over 8 MB; crop it with photos.py first.")


def upload_unpublished(pg, path):
    """Upload a photo to the Page without posting it. Returns its id."""
    return call("POST", f"{pg['id']}/photos", pg["access_token"], {"published": "false", "temporary": "true"}, {"source": path})["id"]


def fb(a, pg, caption):
    if not a.now:
        when = datetime.fromisoformat(a.when)
        if when.tzinfo is None:
            sys.exit("--when needs a timezone, e.g. 2026-12-04T18:30-05:00")
        ahead = (when - datetime.now(timezone.utc)).total_seconds()
        if not 600 <= ahead <= 30 * 86400:
            sys.exit("--when must be 10 minutes to 30 days from now.")
        sched = {"published": "false", "scheduled_publish_time": str(int(when.timestamp()))}
    else:
        sched = {"published": "true"}
    print(f"Facebook: {pg['name']} | {'now' if a.now else a.when} | {len(a.photos)} photo(s)\n---\n{caption}\n---")
    if not a.yes:
        return print("Dry run. Add --yes to send.")
    if len(a.photos) == 1:
        r = call("POST", f"{pg['id']}/photos", pg["access_token"], {"caption": caption, **sched}, {"source": a.photos[0]})
    else:
        ids = [upload_unpublished(pg, p) for p in a.photos]
        fields = {"message": caption, **sched}
        for i, pid in enumerate(ids):
            fields[f"attached_media[{i}]"] = json.dumps({"media_fbid": pid})
        r = call("POST", f"{pg['id']}/feed", pg["access_token"], fields)
    print(json.dumps(r))


def wait_ready(container, token):
    for _ in range(30):
        s = call("GET", container, token, {"fields": "status_code"}).get("status_code")
        if s == "FINISHED":
            return
        if s in ("ERROR", "EXPIRED"):
            sys.exit(f"Instagram container {container} failed: {s}")
        time.sleep(5)
    sys.exit(f"Instagram container {container} never finished.")


def ig(a, pg, caption):
    acct = pg.get("instagram_business_account")
    if not acct:
        sys.exit("No Instagram account linked to the Page.")
    if not 1 <= len(a.photos) <= 10:
        sys.exit("Instagram takes 1 to 10 photos.")
    print(f"Instagram: @{acct.get('username')} | NOW | {len(a.photos)} photo(s)\n---\n{caption}\n---")
    if not a.yes:
        return print("Dry run. Add --yes to publish.")
    tok, igid = pg["access_token"], acct["id"]
    # Instagram fetches images by URL, so host each photo as an unpublished Page photo first.
    urls = []
    for p in a.photos:
        pid = upload_unpublished(pg, p)
        imgs = call("GET", pid, tok, {"fields": "images"})["images"]
        urls.append(max(imgs, key=lambda i: i["width"])["source"])
    if len(urls) == 1:
        c = call("POST", f"{igid}/media", tok, {"image_url": urls[0], "caption": caption})["id"]
    else:
        kids = [call("POST", f"{igid}/media", tok, {"image_url": u, "is_carousel_item": "true"})["id"] for u in urls]
        for k in kids:
            wait_ready(k, tok)
        c = call("POST", f"{igid}/media", tok, {"media_type": "CAROUSEL", "children": ",".join(kids), "caption": caption})["id"]
    wait_ready(c, tok)
    r = call("POST", f"{igid}/media_publish", tok, {"creation_id": c})
    link = call("GET", r["id"], tok, {"fields": "permalink"}).get("permalink")
    print(json.dumps({**r, "permalink": link}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["fb", "ig", "scheduled", "cancel"])
    ap.add_argument("photos", nargs="*")
    ap.add_argument("--caption-file")
    ap.add_argument("--when")
    ap.add_argument("--now", action="store_true")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--page", default="mv", help='"mv" (Mount Vernon, default), "lex" (Lexington), or a Page id')
    a = ap.parse_args()
    pg = page(a.page)
    print(f"Page: {pg['name']}" + (f" | Instagram @{pg['instagram_business_account'].get('username')}" if pg.get("instagram_business_account") else ""))
    if a.cmd == "scheduled":
        r = call("GET", f"{pg['id']}/scheduled_posts", pg["access_token"], {"fields": "id,message,scheduled_publish_time"})
        for p in r.get("data", []):
            t = datetime.fromtimestamp(int(p["scheduled_publish_time"]), timezone.utc) if str(p.get("scheduled_publish_time", "")).isdigit() else p.get("scheduled_publish_time")
            print(p["id"], t, (p.get("message") or "")[:70].replace("\n", " "))
        return
    if a.cmd == "cancel":
        if len(a.photos) != 1:
            sys.exit("cancel takes one post id")
        print(f"Delete scheduled Facebook post {a.photos[0]}")
        return print(json.dumps(call("DELETE", a.photos[0], pg["access_token"]))) if a.yes else print("Dry run. Add --yes to delete.")
    if not a.caption_file or not a.photos:
        sys.exit("Need --caption-file and at least one photo.")
    if a.cmd == "fb" and not (a.when or a.now):
        sys.exit("Facebook needs --when (schedule) or --now.")
    check_photos(a.photos)
    caption = open(a.caption_file).read().strip()
    if "—" in caption:
        sys.exit("Caption has an em dash. Fix it first.")
    (fb if a.cmd == "fb" else ig)(a, pg, caption)


if __name__ == "__main__":
    main()
