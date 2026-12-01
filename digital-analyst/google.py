"""Google Analytics (GA4) and Search Console report for firstnaz.net. Runs on Ben's Mac.

  ./edit google login <client_secret.json>   one time: sign in with the Google account that can see
                                             FirstNaz's Analytics and Search Console (same client file
                                             as the YouTube login is fine)
  ./edit google report [--days 28]           print the report and save it to OneDrive
                                             (OneDrive/Digital Audit/google-<date>.md and .json),
                                             where the cloud agents can read it

Read-only (analytics.readonly, webmasters.readonly). The login is stored in the macOS Keychain as
"firstnaz-google", never in files or chat. Standard library only.

Google Cloud project needs these APIs turned on: Google Analytics Data API, Google Analytics Admin API,
Google Search Console API.
"""
from http.server import BaseHTTPRequestHandler, HTTPServer
import base64, hashlib, json, os, secrets, shutil, subprocess, sys, urllib.error, urllib.parse, urllib.request, webbrowser
from datetime import date, timedelta
from pathlib import Path

KC = "firstnaz-google"
SCOPES = "https://www.googleapis.com/auth/analytics.readonly https://www.googleapis.com/auth/webmasters.readonly"
BRAND = ("firstnaz", "first naz", "nazarene", "1st naz", "first church")


# ---------- auth ----------
def kc_get():
    if not shutil.which("security"):
        sys.exit("This runs on Ben's Mac (it reads the login from the macOS Keychain).")
    r = subprocess.run(["security", "find-generic-password", "-s", KC, "-w"], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None


def kc_set(d):
    subprocess.run(["security", "add-generic-password", "-U", "-s", KC, "-a", "firstnaz", "-w", json.dumps(d)], check=True)


def http(method, url, data=None, token=None, form=False):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    body = None
    if data is not None:
        if form:
            body = urllib.parse.urlencode(data).encode()
        else:
            body = json.dumps(data).encode(); h["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h, method=method), timeout=120) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")[:500]
        if "has not been used in project" in msg or "is disabled" in msg:
            msg += "\n\nTurn this API on in Google Cloud (APIs & Services > Library), wait a minute, and run it again."
        sys.exit(f"{method} {url.split('?')[0]} failed ({e.code}): {msg}")


def login(client_file):
    c = json.load(open(Path(client_file).expanduser()))
    c = c.get("installed") or c.get("web") or sys.exit("That isn't an OAuth client file from Google Cloud.")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state, got = secrets.token_urlsafe(16), {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            got.update({k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()})
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers()
            self.wfile.write(b"<p>Signed in. You can close this tab and go back to Claude.</p>")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "consent", "code_challenge": challenge, "code_challenge_method": "S256", "state": state})
    print("Opening Google sign-in. Use the account that can see FirstNaz's Analytics and Search Console.\nIf no browser opens, visit:\n" + url)
    webbrowser.open(url)
    while "code" not in got and "error" not in got:
        srv.handle_request()
    if got.get("error") or got.get("state") != state:
        sys.exit(f"Sign-in didn't finish: {got.get('error', 'state mismatch')}")
    tok = http("POST", "https://oauth2.googleapis.com/token", {
        "code": got["code"], "client_id": c["client_id"], "client_secret": c.get("client_secret", ""),
        "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier}, form=True)
    if "refresh_token" not in tok:
        sys.exit("Google didn't return a refresh token. Remove the app at myaccount.google.com/permissions and try again.")
    cfg = {"client_id": c["client_id"], "client_secret": c.get("client_secret", ""), "refresh_token": tok["refresh_token"]}
    access = tok["access_token"]
    cfg["property"], cfg["site"] = pick_property(access), pick_site(access)
    kc_set(cfg)
    print(f"Saved to Keychain. Analytics property: {cfg['property']}  Search Console: {cfg['site']}")


def access_token(cfg):
    return http("POST", "https://oauth2.googleapis.com/token", {
        "client_id": cfg["client_id"], "client_secret": cfg["client_secret"], "refresh_token": cfg["refresh_token"],
        "grant_type": "refresh_token"}, form=True)["access_token"]


def pick_property(tok):
    r = http("GET", "https://analyticsadmin.googleapis.com/v1beta/accountSummaries?pageSize=200", token=tok)
    props = [(p["property"].split("/")[1], p.get("displayName", ""), a.get("displayName", ""))
             for a in r.get("accountSummaries", []) for p in a.get("propertySummaries", [])]
    if not props:
        print("  ! This Google account can't see any Analytics properties. Ask whoever set up Analytics to add it as a Viewer.")
        return None
    fit = [p for p in props if "naz" in (p[1] + p[2]).lower()] or props
    for p in props:
        print(f"  Analytics property {p[0]}: {p[1]} ({p[2]})")
    return fit[0][0]


def pick_site(tok):
    sites = [s["siteUrl"] for s in http("GET", "https://www.googleapis.com/webmasters/v3/sites", token=tok).get("siteEntry", [])]
    fit = [s for s in sites if "firstnaz" in s]
    if not fit:
        print("  ! This Google account can't see firstnaz.net in Search Console. Add it as a user there (or verify the site).")
        return None
    return sorted(fit, key=lambda s: not s.startswith("sc-domain:"))[0]


# ---------- GA4 ----------
def ga(tok, prop, days, dims, metrics, limit=10, order=None):
    end = date.today() - timedelta(days=1)
    body = {"dateRanges": [{"startDate": str(end - timedelta(days=days - 1)), "endDate": str(end)},
                           {"startDate": str(end - timedelta(days=2 * days - 1)), "endDate": str(end - timedelta(days=days))}],
            "dimensions": [{"name": d} for d in dims], "metrics": [{"name": m} for m in metrics], "limit": limit * 3}
    if order:
        body["orderBys"] = [{"metric": {"metricName": order}, "desc": True}]
    r = http("POST", f"https://analyticsdata.googleapis.com/v1beta/properties/{prop}:runReport", body, token=tok)
    rows = {}
    for row in r.get("rows", []):
        key = tuple(d["value"] for d in row["dimensionValues"])
        vals = [float(m["value"]) for m in row["metricValues"]]
        # with 2 date ranges GA adds a dateRange dimension at the end
        k, period = key[:-1], key[-1]
        rows.setdefault(k, {})[period] = vals
    out = []
    for k, per in rows.items():
        cur, prev = per.get("date_range_0", [0] * len(metrics)), per.get("date_range_1", [0] * len(metrics))
        out.append({"key": " | ".join(k) or "total", **{m: cur[i] for i, m in enumerate(metrics)},
                    "prev": {m: prev[i] for i, m in enumerate(metrics)}})
    sort = order or metrics[0]
    return sorted(out, key=lambda x: x[sort], reverse=True)[:limit]


# ---------- Search Console ----------
def gsc(tok, site, days, dim, limit=25):
    end = date.today() - timedelta(days=3)  # Search Console data lags ~2-3 days
    body = {"startDate": str(end - timedelta(days=days - 1)), "endDate": str(end), "dimensions": [dim], "rowLimit": limit}
    r = http("POST", f"https://www.googleapis.com/webmasters/v3/sites/{urllib.parse.quote(site, safe='')}/searchAnalytics/query", body, token=tok)
    return [{"key": row["keys"][0], "clicks": row["clicks"], "impressions": row["impressions"],
             "ctr": round(row["ctr"] * 100, 1), "position": round(row["position"], 1)} for row in r.get("rows", [])]


def pct(cur, prev):
    return "new" if not prev else f"{(cur - prev) / prev * 100:+.0f}%"


def report(days):
    cfg = kc_get() or sys.exit("Not signed in. Run: ./edit google login <client_secret.json>")
    tok = access_token(cfg)
    data, md = {"generated": str(date.today()), "days": days}, [f"# firstnaz.net: Google report ({date.today()}, last {days} days vs the {days} before)\n"]
    if cfg.get("property"):
        p = cfg["property"]
        tot = ga(tok, p, days, [], ["activeUsers", "newUsers", "sessions", "engagementRate", "screenPageViews", "keyEvents"], 1)
        data["totals"] = tot
        if tot:
            t = tot[0]
            md.append("## Analytics totals")
            for m in ["activeUsers", "newUsers", "sessions", "screenPageViews", "keyEvents"]:
                md.append(f"- {m}: {t[m]:.0f} ({pct(t[m], t['prev'][m])})")
            md.append(f"- engagementRate: {t['engagementRate'] * 100:.0f}% (was {t['prev']['engagementRate'] * 100:.0f}%)")
        sections = [
            ("Traffic sources", ["sessionDefaultChannelGroup"], ["sessions", "engagedSessions", "newUsers"], 10),
            ("Landing pages", ["landingPage"], ["sessions", "engagementRate", "newUsers"], 15),
            ("Most viewed pages", ["pagePath"], ["screenPageViews", "activeUsers"], 15),
            ("Cities", ["city"], ["activeUsers", "sessions"], 10),
            ("Devices", ["deviceCategory"], ["sessions", "engagementRate"], 5),
            ("Key events", ["eventName"], ["keyEvents"], 10),
            ("Outbound clicks and events", ["eventName"], ["eventCount"], 15),
        ]
        for title, dims, mets, lim in sections:
            rows = ga(tok, p, days, dims, mets, lim)
            data[title] = rows
            md.append(f"\n## {title}")
            for r in rows:
                vals = ", ".join(f"{m} {r[m] * 100:.0f}%" if m == "engagementRate" else f"{m} {r[m]:.0f}" for m in mets)
                md.append(f"- {r['key']}: {vals} ({pct(r[mets[0]], r['prev'][mets[0]])})")
    else:
        md.append("No Analytics property saved. Run login again with an account that can see it.")
    if cfg.get("site"):
        s = cfg["site"]
        q, pages = gsc(tok, s, days, "query", 50), gsc(tok, s, days, "page", 15)
        data["searchQueries"], data["searchPages"] = q, pages
        brand = [r for r in q if any(b in r["key"].lower() for b in BRAND)]
        non = [r for r in q if r not in brand]
        md.append(f"\n## Google Search ({s})")
        md.append(f"- Brand searches: {sum(r['clicks'] for r in brand):.0f} clicks, {sum(r['impressions'] for r in brand):.0f} impressions")
        md.append(f"- Non-brand searches: {sum(r['clicks'] for r in non):.0f} clicks, {sum(r['impressions'] for r in non):.0f} impressions")
        md.append("\n### Non-brand queries (how people find us without knowing our name)")
        for r in non[:20]:
            md.append(f"- {r['key']}: {r['clicks']:.0f} clicks, {r['impressions']:.0f} impr, pos {r['position']}")
        md.append("\n### Top pages in Search")
        for r in pages:
            md.append(f"- {r['key']}: {r['clicks']:.0f} clicks, {r['impressions']:.0f} impr, pos {r['position']}")
    else:
        md.append("\nNo Search Console site saved. Run login again with an account that can see firstnaz.net there.")
    text = "\n".join(md) + "\n"
    print(text)
    od = sorted(Path.home().glob("Library/CloudStorage/OneDrive*"))
    if od:
        dest = od[0] / "Digital Audit"
        dest.mkdir(exist_ok=True)
        (dest / f"google-{date.today()}.md").write_text(text)
        (dest / f"google-{date.today()}.json").write_text(json.dumps(data, indent=1))
        print(f"Saved to {dest} (syncs to OneDrive)")
    else:
        print("OneDrive folder not found on this Mac; not saved. Paste the report above to Claude instead.")


def main(args):
    if not args or args[0] in ("-h", "--help"):
        sys.exit(__doc__)
    if args[0] == "login":
        login(args[1] if len(args) > 1 else sys.exit("login needs the client_secret.json path"))
    elif args[0] == "report":
        report(int(args[args.index("--days") + 1]) if "--days" in args else 28)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
