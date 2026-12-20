"""Post an approved Reel from a cloud session (no Keychain): reuses post.py's upload code with
publish.py's proxy-backed Page lookup. Needs rupload.facebook.com allowed in the environment.
Instagram posts now only; Facebook can be scheduled. Nothing is sent without --yes.
usage: cloud_reel.py fb|ig mv|lex VIDEO CAPTION_FILE [ISO_WHEN] [--yes]"""
import sys
sys.path[:0] = ["/home/user/firstnaz-skills/video-edit", "/home/user/firstnaz-skills/social"]
import post, publish
plat, which, video, capf = sys.argv[1:5]
rest = sys.argv[5:]; yes = "--yes" in rest; rest = [a for a in rest if a != "--yes"]
when = post.parse_when(rest[0]) if rest else None
pg = publish.page(which)
print("Page:", pg["name"], "| Instagram @" + (pg.get("instagram_business_account") or {}).get("username", "?"))
cap = open(capf).read().strip()
print(plat, "| when:", when, "\n---\n" + cap + "\n---")
if not yes: sys.exit("Dry run. Add --yes to send.")
post.fb_reel(pg, video, cap, when) if plat == "fb" else post.ig_reel(pg, video, cap)
