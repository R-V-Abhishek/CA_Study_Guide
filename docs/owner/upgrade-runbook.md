# Upgrade runbook (owner)

This replaces the running v2 release with a newer one. The live server has been `caf-cloud` since 2026-12-29 ([Google Cloud runbook](gcp-runbook.md)); where a step says caf-home, use caf-cloud. It keeps every row of your study data. The first install was the [D1 runbook](d1-runbook.md); this runbook covers every release after it.

Labels:
- **[agent, laptop]**, **[agent, cafdeploy]**: an agent may run the step for you, or you can.
- **[you, sudo]**: you run it on caf-home with your own sudo password. Agents never do these.
- **[you, laptop]**: you do it in your browser.

Every `castudy2-host` command accepts `--dry-run`. `HOST` means `cafdeploy@caf-home` over the tailnet. `<v>` is the release version (for example `0.2.0`).

## A. Build and copy
1. **[agent, laptop]** Tag the release on `v2` and push the tag. CI builds and checks the bundle:
   ```sh
   git tag castudy2-v<v> && git push origin castudy2-v<v>
   gh run watch "$(gh run list --workflow release-bundle.yml -L 1 --json databaseId -q '.[0].databaseId')"
   gh run download <run id> -D data/releases/<v>
   ```
2. **[agent, laptop]** Export the content pack: the dev-made content caf-home can't rebuild, manual tags and the published revision sheets.
   ```sh
   uv run caf2 content export --out data/packs/content-<v>.json
   ```
3. **[agent, laptop]** Copy both to caf-home over the tailnet, and refresh the kit's host tool from the tag. Never use GitHub for the pack, because it holds ICAI-derived data. `load` installs the copy of `castudy2-host` it runs from, not one from the bundle. So a release with a newer host tool must be loaded from the refreshed kit (found during 0.2.0).
   ```sh
   scp data/releases/<v>/castudy2-<v>-linux-amd64.tar.gz* HOST:~/incoming/
   scp data/packs/content-<v>.json HOST:~/incoming/
   git show castudy2-v<v>:deploy/castudy2-host > /tmp/castudy2-host && scp /tmp/castudy2-host HOST:~/castudy2-kit/castudy2-host
   ```
   If `deploy/systemd/` changed, the units need the owner's sudo (D1 runbook step 5).

## B. Load and switch
4. **[agent, cafdeploy]** Verify and load the bundle. The previous release stays under `/opt/castudy2/releases/`.
   ```sh
   ~/castudy2-kit/castudy2-host load ~/incoming/castudy2-<v>-linux-amd64.tar.gz
   ```
   It prints a `CASTUDY2_IMAGE=...` line.
5. **[you, sudo]** Put that line into the settings file, replacing the old `CASTUDY2_IMAGE` line. Change nothing else.
   ```sh
   sudoedit /etc/castudy2/compose.env
   ```
6. **[agent, cafdeploy]** Upgrade. This makes a verified (and encrypted) backup, runs the migrations, then starts the app and waits until `/api/ready` reports the new API version.
   ```sh
   /opt/castudy2/current/castudy2-host --dry-run upgrade
   /opt/castudy2/current/castudy2-host upgrade
   ```

## C. Content
7. **[agent, cafdeploy]** Import the content pack: check it first, then apply it. The pack carries manual tags and published sheets. A tag you have picked yourself on the server is kept, never overwritten; one set by a script or an earlier pack is replaced by the pack's (since 0.4.2). A sheet already there with the same source signature and blocks is left as it is; a different one is replaced by the pack's, and the block flags on it are dropped (the report counts them). Your attempts, logs, plans, notes and item flags are never touched. An unresolved key (a missing concept, document, item or examiner comment) fails the import, lists every such key and changes nothing. The report shows tags and sheets: applied, unchanged, replaced, kept, unresolved.
   ```sh
   mkdir -p /srv/castudy2/backups/packs && mv ~/incoming/content-<v>.json /srv/castudy2/backups/packs/
   /opt/castudy2/current/castudy2-host content-import --check /srv/castudy2/backups/packs/content-<v>.json
   /opt/castudy2/current/castudy2-host content-import /srv/castudy2/backups/packs/content-<v>.json
   ```
8. **[agent, cafdeploy]** Rebuild the exam analysis (about 2 s):
   ```sh
   /opt/castudy2/current/castudy2-host analyse
   ```

## D. Check
9. **[you, laptop]** Sign in at `https://caf-home.tailf901d2.ts.net`. Check that Today shows your plan and that your history is still there. Then check what this release adds (its stage retro lists it).

## Rollback
Use the backup that step 6 made (its name is in `castudy2-host status` under `upgrades`).
1. **[agent, cafdeploy]** With the new image still selected, migrate down to the previous release's head (its `migration_head` is in `/opt/castudy2/releases/<old>/manifest.json`):
   ```sh
   /opt/castudy2/current/castudy2-host downgrade <old migration head>
   ```
2. **[you, sudo]** Set `CASTUDY2_IMAGE` back to the previous release's image.
3. **[agent, cafdeploy]** Point `current` back at the previous release and start it:
   ```sh
   ln -sfn releases/<old> /opt/castudy2/current && /opt/castudy2/current/castudy2-host start
   ```

Rows written by the newer release's own tables go away with its migrations. Manual tags imported in step 7 stay: the older release reads them like any other tag.

## Releases
| Version | Date | What | Migration |
|---|---|---|---|
| 0.1.2 | 2026-12-12 | D1 cutover | 0005_study_api |
| 0.2.0 | 2026-12-14 | A1 exam analysis (API 1.5.0) and the A1 follow-ups. Upgraded 03:13 UTC, backup `castudy2-snapshot-20261214T031259Z-88034e4`; pack: 131 manual tags applied; analyse run 47 | 0006_exam_analysis |
| 0.3.0 | 2026-12-22 | R1 revision sheets (API 1.6.0). Upgraded 02:44 UTC, backup `castudy2-snapshot-20261222T024331Z-444daeb`. The pack's `content-import --check` failed (49 ambiguous examiner-comment keys) and changed nothing, so 0.3.1 followed | 0007_revision_sheets |
| 0.3.1 | 2026-12-22 | Content packs key examiner comments by paper too. Upgraded 03:06 UTC, backup `castudy2-snapshot-20261222T030548Z-df4f8c8`; pack: 45 FR sheets applied, manual tags 46 applied, 112 unchanged, 19 kept; analyse run | 0007_revision_sheets |
| 0.4.0 | 2026-12-29 | U1 minimal UI (API 1.7.0). Fresh install on caf-cloud, without study history ([Google Cloud runbook](gcp-runbook.md)) | 0007_revision_sheets |
| 0.4.1 | 2026-12-29 | Page rendering uses less memory; redrafting a plan no longer fails after a revision was moved by hand. Upgraded 16:35 UTC, backup `castudy2-snapshot-20261229T163336Z-942e26e`; row counts of all 29 tables unchanged. No content pack or analyse run needed | 0007_revision_sheets |
| 0.4.2 | 2027-01-01 | Content packs replace tags set by scripts or earlier packs (the owner's own picks stay); `analyse` keeps examiner-comment ids; sheets draw Greek letters and italics, and fit a phone screen. Upgraded 16:10 UTC, backup `castudy2-snapshot-20270101T161019Z-ed2ab8d`; pack: 97 sheets applied (AFM, Audit, Direct Tax, Paper 5), 45 unchanged, manual tags 45 applied, 16 replaced, 161 unchanged; analyse run 51. Only content tables changed | 0007_revision_sheets |
