# FirstNaz Skills

Automations for Mount Vernon First Church of the Nazarene, run by Claude scheduled tasks for Ben Slater. One folder per skill; each folder's `SKILL.md` is the full instructions.

| Skill | What it does | Schedule (Eastern) |
|---|---|---|
| [sermon-notes](sermon-notes/SKILL.md) | Interactive sermon notes at firstnaz.net/sermon-notes | Fri preview, Sat checks, Sun 12:01 AM publish |
| [weekly-guide](weekly-guide/SKILL.md) | Weekly Guide email to volunteers, leaders and board | Wed proof, Thu/Fri follow-up and send |
| [announcements](announcements/SKILL.md) | Sunday morning announcements | Tue proposal, Fri final |
| [digital-analyst](digital-analyst/SKILL.md) | Website, SEO and social media audits focused on reaching people who don't go to church. Latest audit in `digital-analyst/audits/` | On demand |
| [social](social/SKILL.md) | Sunday shot list and 1 Reel to film (with a trending reference), then 2 to 3 posts a week from real Sunday photos (captions, crops, Sunday Social graphic ideas). Reviewed in Claude, not email | Thu prep, Mon drafts |
| [video-edit](video-edit/SKILL.md) | Two-angle talking-head edits: sync, color match, cuts, b-roll, music, captions, vertical shorts. Runs on Ben's Mac | On demand |

GitHub Pages serves this repo at https://benslater01.github.io/firstnaz-skills/ (sermon notes widget, Weekly Guide images, announcement Word docs).

**Email:** every email sent from Ben's Outlook (except the Weekly Guide) goes out with his HTML signature through [email/README.md](email/README.md).

**This repo is public.** Never commit recipient lists or personal email addresses.

To add a skill: make a new folder with a `SKILL.md` (front matter `name` and `description`, then the instructions), and point its scheduled task at that file.
