# Sending email from Ben's FirstNaz Outlook

Every email these skills send from Bslater@firstnaz.net ends with Ben's real HTML signature (logo, name, title, phone, campus). **The Weekly Guide skill is the one exception: it keeps its own design and sending rules.**

Why not outlook_send_mail: the Microsoft 365 connector strips images, and Graph never adds Ben's saved Outlook signature. So emails go through Ben's Power Automate Outbox flow, which sends full HTML from his Outlook.

## How to send
1. Write the body to a scratchpad file (HTML from a skill's build script, or plain text with `--text`). Don't type a sign-off name or signature; the script adds it. A closing line like "Thanks, Zeke!" is fine.
2. `python3 email/outbox.py --to "<addresses, ; separated>" [--bcc "<addresses>"] --subject "<subject>" [--text] <body file> > <scratchpad>/out.json`
   - The flow has no CC. When a skill says "Ben in CC", put Bslater@firstnaz.net in `--bcc` instead (or in `--to` when the email is to Ben).
3. Upload out.json with sharepoint_upload_file (content = the JSON text, conflictBehavior "fail") to the Outbox folder: drive `b!9bbHHDG2oUyuvBIuSQuQBkBGTVcjBh1DvXkuO2wMKIjoY8Ybc6kuSIQnCsePhEei`, folder id `01JV6PCJPF2D72ASF3HJEJNJFHLM6B6K2A` (OneDrive "Weekly Guide/Outbox"). Name it `<YYYY-MM-DD>-<skill>-<short-name>.json` so it never collides with the guide.
4. Uploading IS sending. One upload per email, never re-upload. Only new files trigger the flow.
5. Confirm: after about 5 minutes, search Sent Items for the subject sent after the upload. If it's not there after about 15 minutes, the flow is off: don't upload again. Fall back to outlook_send_mail (bodyType html, same body, the text signature from `signature.html` without the logo) only for emails to Ben himself; for emails to anyone else, tell Ben and wait.

## Drafts
Outlook drafts made by the connector can't hold images. When a skill makes a draft for Ben to send himself, leave the signature off and tell him to insert his signature in Outlook before sending.

## Signature
`signature.html` is the one source. The logo is `weekly-guide/img/logo-1n.png`, served from GitHub Pages. To change the title, phone or logo, edit that file and push to main.
