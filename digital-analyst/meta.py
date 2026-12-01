"""Read-only Facebook Page and Instagram insights from Meta's Graph API.

Usage:
  python3 meta.py               # last 28 days
  python3 meta.py --days 90     # longer window (account metrics are fetched in 30-day chunks)
  python3 meta.py --json out.json   # also save raw results (keep it out of the repo)

Auth: the cloud environment's network proxy adds the System User token to every
request to graph.facebook.com, so no token lives in this file or the repo. Outside
that environment, set META_TOKEN.

Meta renames and retires insights metrics often. Each metric is requested on its
own; any that Meta rejects are listed under "skipped" instead of failing the run.
"""
import argparse, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

VERSION = os.environ.get("META_GRAPH_VERSION", "v24.0")
BASE = f"https://graph.facebook.com/{VERSION}"
TOKEN = os.environ.get("META_TOKEN", "proxy-injected")  # the proxy replaces this

PAGE_METRICS = ["page_media_view", "page_total_media_view_unique", "page_impressions_unique",
                "page_post_engagements", "page_follows", "page_daily_follows_unique", "page_video_views"]
POST_METRICS = ["post_media_view", "post_total_media_view_unique", "post_impressions_unique",
                "post_clicks", "post_video_views"]
IG_ACCOUNT_METRICS = ["reach", "views", "accounts_engaged", "total_interactions", "shares", "saves",
                      "profile_links_taps", "follows_and_unfollows"]
IG_MEDIA_METRICS = ["reach", "views", "shares", "saved", "total_interactions", "follows", "profile_visits"]

skipped = set()


def get(path, token=None, **params):
    if token:
        params["access_token"] = token
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            err = json.loads(body)["error"]
        except Exception:
            err = {"message": body[:300]}
        raise RuntimeError(f"{e.code} {err.get('message')}") from None


def one_metric(path, metric, token=None, **params):
    try:
        return get(path, token, metric=metric, **params).get("data", [])
    except RuntimeError as e:
        skipped.add(f"{metric}: {e}")
        return []


def total(values):
    return sum(v.get("value", 0) for v in values if isinstance(v.get("value"), (int, float)))


def chunks(days):
    end = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=days)
    while start < end:
        stop = min(start + timedelta(days=30), end)
        yield int(start.timestamp()), int(stop.timestamp())
        start = stop


def page_report(days):
    pages = get("me/accounts", fields="id,name,access_token,instagram_business_account{id,username}").get("data", [])
    if not pages:
        sys.exit("No Pages found. Assign the FirstNaz Page to the System User in Business Settings.")
    out = []
    for p in pages:
        ptoken, pid = p["access_token"], p["id"]
        info = get(pid, ptoken, fields="name,followers_count,fan_count,link")
        metrics = {}
        for m in PAGE_METRICS:
            vals = []
            for since, until in chunks(days):
                for row in one_metric(f"{pid}/insights", m, ptoken, period="day", since=since, until=until):
                    vals += row.get("values", [])
            if vals:
                # page_follows is a running follower count, so report the latest day, not a sum
                metrics[m] = vals[-1].get("value") if m == "page_follows" else total(vals)
        since = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
        posts = get(f"{pid}/posts", ptoken, since=since, limit=100,
                    fields="id,message,created_time,permalink_url,shares,"
                           "reactions.summary(total_count).limit(0),comments.summary(total_count).limit(0)").get("data", [])
        for post in posts:
            post["insights"] = {}
            for m in POST_METRICS:
                for row in one_metric(f"{post['id']}/insights", m, ptoken):
                    v = row.get("values", [{}])[0].get("value")
                    if isinstance(v, (int, float)):
                        post["insights"][m] = v
        out.append({"page": info, "metrics": metrics, "posts": posts, "instagram": p.get("instagram_business_account")})
    return out


def ig_report(ig, days):
    igid = ig["id"]
    info = get(igid, fields="username,followers_count,media_count,biography,website")
    metrics = {}
    for m in IG_ACCOUNT_METRICS:
        for since, until in chunks(days):
            for row in one_metric(f"{igid}/insights", m, period="day", metric_type="total_value",
                                  since=since, until=until):
                v = row.get("total_value", {}).get("value", 0)
                metrics[m] = metrics.get(m, 0) + (v if isinstance(v, (int, float)) else 0)
    since = datetime.now(timezone.utc) - timedelta(days=days)
    media, after = [], None
    while True:
        params = {"fields": "id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count", "limit": 50}
        if after:
            params["after"] = after
        page = get(f"{igid}/media", **params)
        batch = page.get("data", [])
        fresh = [x for x in batch if datetime.fromisoformat(x["timestamp"].replace("+0000", "+00:00")) >= since]
        media += fresh
        after = page.get("paging", {}).get("cursors", {}).get("after")
        if len(fresh) < len(batch) or not after or not page.get("paging", {}).get("next"):
            break
    for x in media:
        x["insights"] = {}
        for m in IG_MEDIA_METRICS:
            for row in one_metric(f"{x['id']}/insights", m):
                v = row.get("values", [{}])[0].get("value")
                if isinstance(v, (int, float)):
                    x["insights"][m] = v
    return {"account": info, "metrics": metrics, "media": media}


def short(text, n=70):
    t = " ".join((text or "").split())
    return t[:n] + ("..." if len(t) > n else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=28)
    ap.add_argument("--json")
    a = ap.parse_args()
    started = time.time()
    result = {"generated": datetime.now(timezone.utc).isoformat(), "days": a.days, "graph_version": VERSION}
    result["facebook"] = page_report(a.days)
    result["instagram"] = [ig_report(p["instagram"], a.days) for p in result["facebook"] if p.get("instagram")]

    for fb in result["facebook"]:
        pg = fb["page"]
        print(f"\n== Facebook: {pg.get('name')}  followers {pg.get('followers_count')}  likes {pg.get('fan_count')}")
        for k, v in fb["metrics"].items():
            print(f"  {k}: {v}")
        print(f"  posts in last {a.days} days: {len(fb['posts'])}")
        rank = lambda p: max(p["insights"].values(), default=0)
        for p in sorted(fb["posts"], key=rank, reverse=True)[:15]:
            print(f"  - {p['created_time'][:10]} | {short(p.get('message'))} | reactions {p.get('reactions', {}).get('summary', {}).get('total_count', 0)}"
                  f" comments {p.get('comments', {}).get('summary', {}).get('total_count', 0)} shares {p.get('shares', {}).get('count', 0)} | {p['insights']}")
    for ig in result["instagram"]:
        acc = ig["account"]
        print(f"\n== Instagram: @{acc.get('username')}  followers {acc.get('followers_count')}  posts {acc.get('media_count')}")
        for k, v in ig["metrics"].items():
            print(f"  {k}: {v}")
        print(f"  posts in last {a.days} days: {len(ig['media'])}")
        for x in sorted(ig["media"], key=lambda x: x["insights"].get("reach", 0), reverse=True)[:15]:
            print(f"  - {x['timestamp'][:10]} {x.get('media_product_type', x.get('media_type'))} | {short(x.get('caption'))}"
                  f" | likes {x.get('like_count', 0)} comments {x.get('comments_count', 0)} | {x['insights']}")
    if not result["instagram"]:
        print("\nNo Instagram account linked to the Page (needs a Business or Creator account linked in Page settings).")
    if skipped:
        print("\nSkipped metrics (Meta rejected them; update the lists at the top of meta.py):")
        for s in sorted(skipped):
            print("  " + s[:200])
    if a.json:
        with open(a.json, "w") as f:
            json.dump(result, f, indent=1)
    print(f"\nDone in {time.time() - started:.0f}s")


if __name__ == "__main__":
    main()
