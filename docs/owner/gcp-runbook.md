# Google Cloud runbook (owner)

Puts CA Study Guide 2.0 on a new Google Cloud server, `caf-cloud`, replacing caf-home. Installed with release **0.4.0** (`linux/amd64`, includes the U1 UI); later releases follow the [upgrade runbook](upgrade-runbook.md). Status: **live; steps 1–27 done 2026-12-29; the move to `e2-micro` (step 28) is next, after about a week on 0.4.1.**

- **[you, browser]**, **[you, server]** and **[you, Mac]** are yours. They cover accounts, secrets and everything that needs `sudo`.
- **[agent]** steps run as `cafdeploy`, without `sudo`. Agents never read `/etc/castudy2/compose.env`.
- Never paste a password, card number, client secret or private key into a chat.

This is a fresh install with no v1 on the server, so **do not use** the `stage`, `activate` or `rollback` commands of `castudy2-host`. They expect v1.

## A. Google account

1. **[you, browser]** Use the personal Google account. If it already has a billing account, keep it: a new one does not earn another welcome credit.
2. On the Google Developer Program **Benefits** page, apply every unclaimed monthly credit to that billing account, and tick **Always use this billing account**.
3. In <https://console.cloud.google.com>, create a project named `castudy2`, linked to the billing account, and select it in the top bar.
4. **Billing → Credits**: check that the credits are listed, with their amounts and expiry dates.
5. **Billing → Budgets & alerts → Create budget** for project `castudy2`: ₹500 a month, alerts at 50%, 90% and 100%, with credits included, so it warns only about money you would really pay. An alert does not stop charges.
6. Leave the old v1 project alone until the new server works.

## B. Create the server

7. **[you, browser]** Open **Compute Engine → VM instances**, enable the API if asked, then **Create instance**:

   | Setting | Value |
   |---|---|
   | Name | `caf-cloud` |
   | Region | `asia-south1 (Mumbai)`, any zone |
   | Machine | E2 series, `e2-small` (2 vCPU, 2 GB) |
   | Provisioning model | Standard, **not** Spot (Spot servers can be stopped at any time) |
   | Boot disk | Ubuntu 24.04 LTS, **x86/64** (not Arm, not Minimal), Standard persistent disk, 30 GB |
   | Data protection | No backups (we make our own) |
   | Firewall | Leave HTTP and HTTPS **unticked** |
   | Observability | Ops Agent **unticked** (saves memory) |

8. Click **Create**. When it shows a green tick, click **SSH** in its row. A terminal opens in the browser. This is "the server" below.

## C. Prepare the server

9. **[you, server]** Install the tools, set the clock and add swap (spare memory on disk):
   ```sh
   sudo apt-get update
   sudo DEBIAN_FRONTEND=noninteractive apt-get -y upgrade
   sudo apt-get -y install docker.io docker-compose-v2 jq age
   sudo systemctl enable --now docker
   sudo timedatectl set-timezone Asia/Kolkata
   sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   sudo docker compose version
   ```
   The last line must print a version, v2 or later.

10. **[you, server]** Create the app's user:
    ```sh
    sudo adduser --disabled-password --gecos "" cafdeploy
    sudo usermod -aG docker cafdeploy
    sudo install -d -m 700 -o cafdeploy -g cafdeploy /home/cafdeploy/.ssh
    ```

11. **[you, Mac]** Copy the public half of the SSH key made for this server:
    ```sh
    pbcopy < ~/.ssh/castudy2_oracle.pub
    ```
    **[you, server]** Open the file, paste the one long line, then save with Ctrl+O, Enter, Ctrl+X:
    ```sh
    sudo nano /home/cafdeploy/.ssh/authorized_keys
    ```
    Then:
    ```sh
    sudo chown cafdeploy:cafdeploy /home/cafdeploy/.ssh/authorized_keys
    sudo chmod 600 /home/cafdeploy/.ssh/authorized_keys
    ```

12. **[you, server]** Join your private Tailscale network:
    ```sh
    curl -fsSL https://tailscale.com/install.sh | sh
    sudo tailscale up --hostname=caf-cloud
    ```
    Open the link it prints and sign in with the **same Tailscale account** as the Mac.

13. **[you, browser]** At <https://login.tailscale.com/admin/machines>, open the menu for `caf-cloud` and choose **Disable key expiry**. Otherwise it drops off the network after about 180 days. Check that its name is exactly `caf-cloud`, not `caf-cloud-1`.

    The tailnet's access rules are restrictive, so a new server is blocked until it is listed. At <https://login.tailscale.com/admin/acls>, add this inside `"grants"`, with the server's own Tailscale address:
    ```json
    {"src": ["autogroup:owner"], "dst": ["<caf-cloud Tailscale IP>"], "ip": ["tcp:22", "tcp:443"]},
    ```
    A blocked server shows as online in `tailscale status` while SSH times out.

14. **[you, Mac]** Open the Tailscale app and connect it (it was off on 2026-12-28), then test:
    ```sh
    ssh -i ~/.ssh/castudy2_oracle cafdeploy@caf-cloud 'hostname; docker ps'
    ```
    Answer `yes` to the first-time question. It must print a name starting `caf-cloud` and an empty container table.

## D. Sign-in and backup key

15. **[you, browser]** In Auth0, open the CA Study Guide 2.0 application. Add these and keep the existing entries:
    - **Allowed Callback URLs:** `https://caf-cloud.tailf901d2.ts.net/api/auth/callback`
    - **Allowed Logout URLs** and **Allowed Web Origins:** `https://caf-cloud.tailf901d2.ts.net`

16. **[you, Mac]** Make a backup key:
    ```sh
    age-keygen -o ~/castudy2-backup-key.txt && chmod 600 ~/castudy2-backup-key.txt
    ```
    It prints a public key starting `age1`; step 19 needs it. Save the whole file in your password manager: without it, encrypted backups cannot be opened.

**Stop here and tell the agent that the server is ready.**

## E. Copy the files

17. **[agent]** Confirm the server's CPU type, memory, disk and Docker. Make a snapshot with no study history **from a scratch copy** (the development database is not changed), verify it, then copy the kit, release 0.4.0 and snapshot over Tailscale to `~/castudy2-kit` and `~/incoming`.

## F. Install

18. **[you, server]** Create the folders and services:
    ```sh
    sudo chmod +x /home/cafdeploy/castudy2-kit/castudy2-host
    sudo /home/cafdeploy/castudy2-kit/castudy2-host --dry-run prepare
    sudo /home/cafdeploy/castudy2-kit/castudy2-host prepare
    ```
    Change backups from daily to weekly. Daily copies could fill the 30 GB disk:
    ```sh
    sudo mkdir -p /etc/systemd/system/castudy2-backup.timer.d
    printf '[Timer]\nOnCalendar=\nOnCalendar=Sun *-*-* 04:15:00\n' | sudo tee /etc/systemd/system/castudy2-backup.timer.d/weekly.conf
    sudo systemctl daemon-reload
    ```

19. **[you, server]** Add the backup public key (put your own `age1...` value in):
    ```sh
    echo 'age1...' | sudo tee /etc/castudy2/backup-recipient.txt
    sudo chown root:cafdeploy /etc/castudy2/backup-recipient.txt
    sudo chmod 640 /etc/castudy2/backup-recipient.txt
    ```

20. **[you, server]** Write the settings file:
    ```sh
    id -u cafdeploy; id -g cafdeploy; openssl rand -hex 32
    sudo install -m 0640 -o root -g cafdeploy /home/cafdeploy/castudy2-kit/compose.env.example /etc/castudy2/compose.env
    sudo nano /etc/castudy2/compose.env
    ```

    | Line | Value |
    |---|---|
    | `CASTUDY2_UID`, `CASTUDY2_GID` | the first two numbers printed |
    | `CASTUDY2_IMAGE` | `castudy2:0.4.0` |
    | `CASTUDY2_PLATFORM` | leave as `linux/amd64` |
    | `CASTUDY2_POSTGRES_IMAGE` | leave empty |
    | `CASTUDY2_DB_PASSWORD` | the long random value printed |
    | `CASTUDY2_PUBLIC_BASE_URL` | `https://caf-cloud.tailf901d2.ts.net` (no slash at the end) |
    | `CASTUDY2_OIDC_ISSUER`, `_CLIENT_ID`, `_CLIENT_SECRET` | from the Auth0 application page; the issuer is `https://<your Auth0 domain>/`, with the final slash |
    | `CASTUDY2_AUTH_ALLOWED_EMAILS` | the email or emails allowed to sign in |

    Then run `clear` so the password is not left on screen.

21. **[agent]** Load, restore, start and prove recovery:
    ```sh
    ~/castudy2-kit/castudy2-host load ~/incoming/castudy2-0.4.0-linux-amd64.tar.gz
    mv ~/incoming/castudy2-snapshot-* /srv/castudy2/backups/
    /opt/castudy2/current/castudy2-host restore /srv/castudy2/backups/<snapshot folder>
    /opt/castudy2/current/castudy2-host start
    /opt/castudy2/current/castudy2-host verify-recovery
    ```
    Stop if any command fails.

## G. Open the app

22. **[you, server]** Publish it inside Tailscale only, and start it on every boot:
    ```sh
    sudo tailscale serve --bg --https=443 http://127.0.0.1:8800
    sudo systemctl enable --now castudy2.service castudy2-backup.timer
    sudo tailscale serve status
    ```
    The status must say `tailnet only`. Never use `tailscale funnel`: it makes the app public.

23. **[you, Mac]** Open <https://caf-cloud.tailf901d2.ts.net> and sign in. Check Today, a summary, a source page and practice, and that no old study history appears. The first load can be slow while the HTTPS certificate is issued. Phones need the Tailscale app, signed in to the same account.

24. **[you, browser]** Close the server's public SSH door, only after step 14 has worked. In **VPC network → Firewall**:
    - edit `default-allow-ssh`: change the source range from `0.0.0.0/0` to `35.235.240.0/20` (Google's own SSH relay)
    - delete `default-allow-rdp`

    If the console edit does not stick, use Cloud Shell:
    ```sh
    gcloud compute firewall-rules update default-allow-ssh --source-ranges=35.235.240.0/20 --project=castudy2
    ```
    Check from outside that port 22 on the public address is closed; the browser SSH button works either way.

    Repeat the step 14 test. Then try the browser **SSH** button; if it no longer connects, tell the agent before changing anything else.

25. **[you, server]** Run `sudo reboot`. After two minutes, open the app again. It must come back by itself.

26. **[agent]** Run `castudy2-host backup` and `status`, record real memory and disk use, and copy the first encrypted backup off the server.

### Copies on the Mac

`scripts/pull_backup.sh` fetches the newest encrypted backup, checks its hash and keeps the last 4. A launchd job runs it daily at 10:30; it downloads only when there is a new backup, and shows a notification after 9 days without one. Install or update it from the repo root:
```sh
A="$HOME/Library/Application Support/castudy2"; P="$HOME/Library/LaunchAgents/com.castudy.pull-backup.plist"
mkdir -p "$A" && install -m 700 scripts/pull_backup.sh "$A/"
sed -e "s|__HOME__|$HOME|g" -e "s|__DEST__|$PWD/data/backups-cloud|g" deploy/launchd/com.castudy.pull-backup.plist > "$P"
launchctl bootout "gui/$(id -u)/com.castudy.pull-backup" 2>/dev/null; launchctl bootstrap "gui/$(id -u)" "$P"
```
Log: `~/Library/Logs/castudy2-pull-backup.log`. To remove it, run the `launchctl bootout` command and delete the two files.

## H. Keep it cheap

27. **[agent]** Test the app within 1 GB of memory, including a restore and page rendering. Result (2026-12-29, app limited to 260 MB plus swap, database to 180 MB): with 0.4.0, restore, backup and verify passed, but the app crashed after about 240 newly rendered pages. The code released as 0.4.1 rendered 240 pages without a crash. Use 0.4.1 or later on `e2-micro`.
28. **[you]** If it passes, stop the server, change its machine type to `e2-micro` and start it again. Do this before the saved-up credits run out.
29. **[you]** Check **Billing → Reports** after the first week and then monthly. The monthly credit stops when the Google AI plan ends; decide on the next server before then.
