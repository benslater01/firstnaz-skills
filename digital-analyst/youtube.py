"""Print recent YouTube uploads, livestreams and Shorts with view counts.
Usage: python3 youtube.py  (needs www.youtube.com on the network allowlist)"""
import json, re, urllib.request
CH = "https://www.youtube.com/@FirstNazMV"
def data(tab):
    req = urllib.request.Request(f"{CH}/{tab}", headers={"User-Agent": "Mozilla/5.0 Chrome/120", "Accept-Language": "en-US"})
    html = urllib.request.urlopen(req, timeout=30).read().decode()
    return json.loads(re.search(r"var ytInitialData = (\{.*?\});</script>", html).group(1))
def walk(o, rows):
    if isinstance(o, dict):
        if "lockupViewModel" in o:
            md = o["lockupViewModel"].get("metadata", {}).get("lockupMetadataViewModel", {})
            parts = [p.get("text", {}).get("content") for r in md.get("metadata", {}).get("contentMetadataViewModel", {}).get("metadataRows", []) for p in r.get("metadataParts", [])]
            rows.append([md.get("title", {}).get("content")] + [x for x in parts if x])
        if "shortsLockupViewModel" in o:
            om = o["shortsLockupViewModel"].get("overlayMetadata", {})
            rows.append([om.get("primaryText", {}).get("content"), om.get("secondaryText", {}).get("content")])
        for v in o.values(): walk(v, rows)
    elif isinstance(o, list):
        for v in o: walk(v, rows)
for tab in ["videos", "streams", "shorts"]:
    d = data(tab); rows = []; walk(d, rows)
    if tab == "videos":
        s = json.dumps(d); print("subscribers:", re.findall(r'"(\d[\d.,KM]* subscribers)"', s)[:1], re.findall(r'"(\d[\d,]* videos)"', s)[:1])
    print(f"\n== {tab}"); [print(" | ".join(r)) for r in rows]
