# Getting the login-only files (MTPs) into 2.0

ICAI shows current CA Final Mock Test Papers (Series I and II) only to signed-in students, through the BoS Knowledge Portal or the ICAI BOS app. Agents never take your password, session cookies or tokens. Use whichever of these paths works; the first is the least effort.

## Path A — save the listing page (preferred)
1. Open **https://boslive.icai.org** in your browser and sign in with your ICAI student login.
2. Go to **Final → Mock Test Papers** for the May 2027 attempt (Series I and II, question papers and answers).
3. Save that page: **File → Save Page As… → "Webpage, HTML Only"**, into `ca-study-2/data/inbox/pages/`. Name it e.g. `mtp-may2027-series1.html`. Do this once per page if the series are on separate pages.
4. Tell Claude: "MTP pages are in data/inbox/pages".

Claude then parses the saved pages offline with `caf2 fetch --saved-page …`.
- If the PDF links point to the public CDN (`resource.cdn.icai.org`), Claude downloads them like every other ICAI file. No login is needed.
- If the links need a login, Claude tells you, and you use Path B or C.

## Path B — download the PDFs yourself
Save each MTP PDF into `ca-study-2/data/inbox/`. Then tell Claude, or run this yourself:

```bash
uv run caf2 import
```

The command reads the paper, series, attempt and question/answer from each file's first page and stores the file by its hash. It then moves the file to `data/inbox/done/`. Any file it can't identify stays in the inbox and is listed.

## Path C — run the authenticated download yourself
Use this only if Path A shows the PDFs need a login and Path B is too many clicks. Claude will add a `caf2 fetch-auth` command, which **you** run in your own terminal:
- it prompts for the cookie with hidden input
- the cookie is kept only in memory and never written to disk or logs
- it downloads into `data/inbox/`, after which `caf2 import` runs as in Path B

Claude never runs this command and never sees the cookie.
