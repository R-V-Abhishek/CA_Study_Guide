# D1 cutover runbook (owner)

This moves CA Study Guide 2.0 onto caf-home next to v1, checks it on a staging URL, then switches the main URL to it.

- **[you, sudo]** means you run it on caf-home with your own sudo password. Agents never do these.
- **[agent, cafdeploy]** means the command runs as `cafdeploy`, with no sudo. An agent may run it for you, or you can.
- **[you, laptop]** means you run it on your laptop.

Every `castudy2-host` command accepts `--dry-run`. It prints what it would change and changes nothing. Use it first if you are unsure.

v1 is never touched until step 17 (`activate`). Until then it keeps serving the main URL.

Throughout, `HOST` means `cafdeploy@caf-home` over the tailnet.

## A. Before you start

1. **[you, laptop]** In the Auth0 dashboard, open the CA Study Guide 2.0 application. Add these two URLs to **Allowed Callback URLs** (keep the existing ones):
   - `https://caf-home.tailf901d2.ts.net/api/auth/callback`
   - `https://caf-home.tailf901d2.ts.net:8443/api/auth/callback`

   Save. Also check **Allowed Logout URLs** and **Allowed Web Origins** list both `https://caf-home.tailf901d2.ts.net` and `https://caf-home.tailf901d2.ts.net:8443`.

2. **[you, laptop]** Get the release bundle. It comes from the GitHub Actions run (manual dispatch) as an artifact. Download both files:
   - `castudy2-<version>-linux-amd64.tar.gz`
   - `castudy2-<version>-linux-amd64.tar.gz.sha256`

3. **[you, laptop]** Create the snapshot from your dev database, then check it. Use the folder `data/snapshots`:
   ```sh
   uv run caf2 snapshot create --out data/snapshots
   uv run caf2 snapshot verify data/snapshots/<the new castudy2-snapshot-... folder>
   ```

4. **[you, laptop]** Copy everything to caf-home over the tailnet. Never through GitHub.
   ```sh
   ssh HOST 'mkdir -p ~/castudy2-kit ~/incoming'
   scp -r deploy/castudy2-host deploy/systemd deploy/compose.env.example HOST:~/castudy2-kit/
   scp castudy2-<version>-linux-amd64.tar.gz castudy2-<version>-linux-amd64.tar.gz.sha256 HOST:~/incoming/
   scp -r data/snapshots/<the snapshot folder> HOST:~/incoming/
   ```

## B. Install on caf-home

5. **[you, sudo]** Create the directories and install the systemd units. This is the only setup step that needs sudo. It never touches v1's folders (`/srv/caf`, `/opt/caf`, `/etc/caf`).
   ```sh
   ssh HOST
   chmod +x ~/castudy2-kit/castudy2-host
   sudo ~/castudy2-kit/castudy2-host --dry-run prepare   # read what it will do
   sudo ~/castudy2-kit/castudy2-host prepare
   ```

6. **[you, sudo]** Write the settings file. Use sudo only to create it. Do **not** paste any secret into a chat.
   ```sh
   sudo install -m 0640 -o root -g cafdeploy ~/castudy2-kit/compose.env.example /etc/castudy2/compose.env
   sudoedit /etc/castudy2/compose.env
   ```
   Fill in:
   - `CASTUDY2_UID` and `CASTUDY2_GID`: the output of `id -u cafdeploy` and `id -g cafdeploy` (the containers run as `cafdeploy`, which owns the data and backup folders).
   - `CASTUDY2_DB_PASSWORD`: generate it on the host with `openssl rand -hex 32`.
   - `CASTUDY2_PUBLIC_BASE_URL`: `https://caf-home.tailf901d2.ts.net:8443` while staging. You change it to `https://caf-home.tailf901d2.ts.net` in step 18.
   - The OIDC values (issuer, client ID, client secret) and the allowed email: copy them by hand from the laptop's `.env`. Do not send them through any tool.
   - `CASTUDY2_IMAGE`: the value that `load` prints in step 7 (come back to this line after step 7).

   Then check the permissions: `ls -l /etc/castudy2/compose.env` should show `-rw-r----- root cafdeploy`.

7. **[agent, cafdeploy]** Verify and load the bundle. This checks the SHA-256, the manifest and the platform, loads the image, and points `/opt/castudy2/current` at it.
   ```sh
   ~/castudy2-kit/castudy2-host load ~/incoming/castudy2-<version>-linux-amd64.tar.gz
   ```
   Copy the `CASTUDY2_IMAGE=...` line it prints into `/etc/castudy2/compose.env` (step 6).

8. **[you, sudo]** Copy v1's backup recipient so v2 backups are encrypted the same way (a public key only):
   ```sh
   sudo install -m 0640 -o root -g cafdeploy /etc/caf/backup-recipient.txt /etc/castudy2/backup-recipient.txt
   ```

9. **[agent, cafdeploy]** Put the snapshot where the tool can see it, then restore it into the empty v2 database. This starts only the database, restores, runs migrations, and clears the sign-in sessions copied from the laptop (`auth_session` and `login_transaction`), so nobody is signed in from the dev copy.
   ```sh
   mv ~/incoming/castudy2-snapshot-* /srv/castudy2/backups/
   /opt/castudy2/current/castudy2-host restore /srv/castudy2/backups/<snapshot folder>
   ```
   A second restore is refused. That protects v2 data once it exists.

10. **[agent, cafdeploy]** Start v2. It waits until `/api/ready` answers and the API version matches the bundle.
    ```sh
    /opt/castudy2/current/castudy2-host start
    ```

## C. Staging

11. **[you, sudo]** Publish v2 on port 8443 of the tailnet name. v1 keeps `/` on port 443.
    ```sh
    sudo /opt/castudy2/current/castudy2-host stage
    ```
    It runs `tailscale serve --bg --https=8443 http://127.0.0.1:8800` and prints the staging URL.

12. **[you, laptop]** Open `https://caf-home.tailf901d2.ts.net:8443`. Sign in with Google (Auth0). Check Today, a source page, practice, the calendar and Settings. Check also that `https://caf-home.tailf901d2.ts.net` still shows v1, unchanged.

## D. Bring in the latest v1 data

13. **[you, sudo or cafdeploy]** Export v1's data again, as you did in B4: read only, from the running v1, with `scripts/v1_export.py`. The file holds personal data and is written with mode 0600. Put it at `~/incoming/v1-export.json`, then:
    ```sh
    mv ~/incoming/v1-export.json /srv/castudy2/data/inbox/v1-export.json
    ```
    (Copy `scripts/v1_export.py` to the host first if you need it; the usage is in `docs/api/v1-export.md`.)

    v1 has two active users since 2026-11, so pass `--user-id 1` (you; the second account is not migrated). The export can run inside v1's running web container, as its read-only backup role, with no new container:
    ```sh
    # from the laptop
    ssh HOST 'umask 077; f=/srv/castudy2/data/inbox/v1-export.json; docker exec -i caf-web-1 sh -c \
      '"'"'exec python3 - --database-url "$BACKUP_DATABASE_URL" --user-id 1 --out -'"'"' > $f.tmp && mv $f.tmp $f' \
      < scripts/v1_export.py
    ```

14. **[agent, cafdeploy]** Import it. This is safe to repeat. The built-in verifier compares every row; it must report `0` mismatches.
    ```sh
    cd /opt/castudy2/current
    docker compose -p castudy2 --env-file /etc/castudy2/compose.env -f compose.yml --profile tools \
      run --rm admin import-v1 /srv/castudy2/data/inbox/v1-export.json --dry-run \
      --report /srv/castudy2/data/inbox/import-report-dry-run.json
    docker compose -p castudy2 --env-file /etc/castudy2/compose.env -f compose.yml --profile tools \
      run --rm admin import-v1 /srv/castudy2/data/inbox/v1-export.json \
      --report /srv/castudy2/data/inbox/import-report.json
    ```
    Write down the counts it prints.

## E. Prove recovery, then switch

15. **[agent, cafdeploy]** Take a fresh snapshot of v2, restore it into a throwaway Postgres on caf-home, and compare every count and hash. The throwaway container is removed afterwards. This is required before `activate`.
    ```sh
    /opt/castudy2/current/castudy2-host verify-recovery
    ```
    If it fails, stop. Do not activate.

16. **[you, sudo]** Take the final v1 backup. Use the way you normally do:
    ```sh
    sudo systemctl start caf-backup.service
    ls -ltd /srv/caf/backups/* | head -3        # the newest folder is the one
    ```
    (Or run v1's own `caf-host backup`.) The backup must be less than 24 hours old.

17. **[you, sudo]** Activate. This is the switch. It checks that a passing `verify-recovery` is newer than the restore and that the v1 backup exists, then:
    - sets Serve `/` on port 443 to v2 (`tailscale serve --bg --https=443 http://127.0.0.1:8800`; it changes only the root of the 443 listener),
    - stops `caf.service` (v1's data, images and backups stay),
    - disables `caf-watch.timer` and `caf-backup.timer`,
    - enables and starts `castudy2.service` and the v2 backup timer,
    - records the previous Serve target and timestamps in `/srv/castudy2/installation.json`, for rollback.
    ```sh
    sudo /opt/castudy2/current/castudy2-host --dry-run activate --v1-backup /srv/caf/backups/<newest folder>
    sudo /opt/castudy2/current/castudy2-host activate --v1-backup /srv/caf/backups/<newest folder>
    ```

18. **[you, sudo]** Change the public URL in the settings file to `https://caf-home.tailf901d2.ts.net`, then restart v2 so sign-in redirects to the main URL:
    ```sh
    sudoedit /etc/castudy2/compose.env      # CASTUDY2_PUBLIC_BASE_URL
    sudo systemctl restart castudy2.service
    ```

19. **[you, laptop]** Open `https://caf-home.tailf901d2.ts.net`, sign in, and repeat the checks from step 12.

20. **[agent, cafdeploy]** Run the first backup by hand and check it:
    ```sh
    /opt/castudy2/current/castudy2-host backup
    /opt/castudy2/current/castudy2-host status
    ```
    The daily `castudy2-backup.timer` runs at about 04:15 IST and keeps 14 days. Snapshots named in the receipt (the restored one and the recovery one) are never pruned.

21. **[you, sudo]** Turn staging off. After step 18 the app accepts writes (saving, sign-out) only from the main URL, so a `:8443` tab can read but gets `403 csrf_rejected` on every save. Close those tabs, then:
    ```sh
    sudo tailscale serve --https=8443 off
    ```
    This removes only the 8443 listener. `/` on 443 and rollback are not affected.

## F. Rollback

If something is wrong after step 17, one command puts v1 back:

**[you, sudo]**
```sh
sudo /opt/castudy2/current/castudy2-host rollback
```
It sets Serve `/` back to the recorded v1 target (`http://127.0.0.1:8788`), starts `caf.service`, re-enables v1's timers, and stops and disables `castudy2.service`. v2 data is kept. Run `verify-recovery` again before the next `activate`. The staging URL on 8443 stays configured but will not answer while v2 is stopped.

## G. Look at the state any time

**[agent, cafdeploy]** `/opt/castudy2/current/castudy2-host status` shows the receipt, containers, readiness, Serve and the last backup. `sudo tailscale serve status` shows the full Serve config.
