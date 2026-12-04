# Getting the login-only files (MTPs) into 2.0

ICAI lists CA Final Mock Test Papers (Series I and II) only to signed-in students, on the BoS Knowledge Portal (boslive.icai.org) or in the ICAI BOS app. Agents never take your password, session cookies or tokens.

2.0 collects every current-scheme series from **May 2024** onward (14 series as of Nov 2026). May 2027 series get added the same way once ICAI releases them.

## Path A — save the details pages (preferred)
The PDFs themselves are served without a login from `https://boslive.icai.org/mock_test_paper/<file>.pdf`. Only the file names are behind the login. Owner approved downloading them this way on 2026-12-04, after a one-file probe returned the PDF.

1. Sign in at **https://boslive.icai.org** and open the Mock Test Papers list.
2. For each CA Final series, open its details page: `https://boslive.icai.org/mock_test_paper_details.php?id=N`.
   - You can open the URL directly; you don't need to click "Subscribe → Yes" on the list.
   - Final ids seen on 2026-12-04: May 24: 18, 20 · Nov 24: 32, 38 · May 25: 46, 45 · Sep 25: 53, 54 · Jan 26: 60, 59 · May 26: 65, 66 · Nov 26: 73, 72.
   - If a page comes back empty or sends you back to the list, click "Yes" on that row of the list, then try again.
3. Save each page into `ca-study-2/data/inbox/pages/` with **File → Save Page As… → "Webpage, HTML Only"**. Any file name works.
4. Tell Claude: "MTP pages are in data/inbox/pages".

You never need to click "Questions" or "Answers" on the details page. Their "Subscribe?" pop-ups already contain the file names in the saved HTML.

Claude then runs `caf2 fetch --category mtp --saved-page <each details page>`:
- The parser reads the series and exam from the page heading, the paper from each row, and the question, answer and corrigendum files.
- The files are downloaded through the shared rate limiter, after a robots.txt check.
- Pass only details pages. A saved list page is rejected with a message, before any network request.
- `caf2 fetch` also re-crawls the public listing pages (~6 min).

## Path B — download the PDFs yourself
Use this if the `/mock_test_paper/` files ever start needing a login. Save each MTP PDF into `ca-study-2/data/inbox/`, then tell Claude, or run this yourself:

```bash
uv run caf2 import
```

The command reads the paper, series, attempt and question/answer from each file's first page and stores the file by its hash. It then moves the file to `data/inbox/done/`. Any file it can't identify stays in the inbox and is listed.

## Path C — run the authenticated download yourself
Use this only if Path A stops working and Path B is too many clicks. Claude will add a `caf2 fetch-auth` command, which **you** run in your own terminal:
- it prompts for the cookie with hidden input
- the cookie is kept only in memory and never written to disk or logs
- it downloads into `data/inbox/`, after which `caf2 import` runs as in Path B

Claude never runs this command and never sees the cookie.

## Privacy
Saved pages contain your ICAI registration number. They stay in the gitignored `data/` folder. The parser test fixture (`tests/fixtures/icai/mtp_details.html`) is trimmed by `scripts/trim_icai_fixture.py`, which drops that number.
