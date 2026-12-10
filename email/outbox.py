"""Wrap an email body with Ben's signature and print the Power Automate Outbox JSON.

  python3 email/outbox.py --to "a@x;b@y" [--bcc "c@z"] --subject "..." body.html > out.json
  python3 email/outbox.py --to ... --subject ... --text body.txt > out.json   (plain text body)

Upload out.json to OneDrive "Weekly Guide/Outbox" (see email/README.md); the flow sends it
from Ben's Outlook as HTML. Never commit the output (it has addresses).
"""
import argparse, html, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIG = open(os.path.join(HERE, "signature.html")).read()

ap = argparse.ArgumentParser()
ap.add_argument("--to", required=True)
ap.add_argument("--bcc", default="")
ap.add_argument("--subject", required=True)
ap.add_argument("--text", action="store_true", help="body file is plain text")
ap.add_argument("body")
a = ap.parse_args()

body = open(a.body).read()
if "—" in body or "—" in a.subject:
    sys.exit("outbox.py: em dash found; rewrite without it")
if a.text:
    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    body = "".join("<p>%s</p>" % html.escape(p).replace("\n", "<br>") for p in paras)
wrap = '<div style="font-family: Arial, sans-serif; font-size: 14px; color: #000000;">%s</div>'
if re.search(r"</body>", body, re.I):
    out = re.sub(r"</body>", SIG + "</body>", body, count=1, flags=re.I)
else:
    out = "<!DOCTYPE html><html><head><meta charset=\"UTF-8\"></head><body>%s%s</body></html>" % (wrap % body, SIG)
print(json.dumps({"to": a.to, "bcc": a.bcc, "subject": a.subject, "html": out}))
