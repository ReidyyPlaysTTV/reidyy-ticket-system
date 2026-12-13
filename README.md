# Reidyy Ticket System

Standalone ticket, case, application and community portal. Python 3.11+, cryptography, SQLite, HTML/CSS/JavaScript. This is a rebuild from the original conversation requirements, not recovered Sites source.

## Run or test in GitHub Codespaces

Open **Code → Codespaces → Create codespace on main**. In the terminal:

```sh
pip install -r requirements.txt
HOST=0.0.0.0 python3 server.py
```

Open port 8000 in the Ports tab. **Keep the forwarded port private while demo mode is enabled.** Choose a demo group at sign-in. Management shows all settings. Use a second private browser session for a different demo player. Local Windows: `py server.py`, then http://127.0.0.1:8000. Encrypted SQLite data persists in `rpanel_secure.db`; retain `.rpanel_master.key`.

Pull the newest code before testing. Stop the old process first. Back up the database before upgrading; the first v2 start migrates ticket fields and installs the full default forms/rules. Existing records remain, but the legacy default management configuration is replaced by the v2 defaults. Do not delete your database unless intentionally resetting the test site.

```sh
python -m unittest discover -s tests -v
node --check public/workflows.js
```

## Features

- Reidyy text branding, optional header and staff signature logos, purple/pink customization and responsive hover effects.
- Dashboard actions: Allowlist, Developer, Staff, App Reviewer, custom work and tickets.
- Personal tickets plus staff Open Tickets workspace; claimed/unclaimed/mine/resolved filters and ID/title/player search.
- Ticket statuses, priorities, staff assignment, participant management, private notes, evidence URLs, role badges, staff signatures and read-only resolved tickets.
- Distinct category icons and visual add/edit/remove category/template editors. Existing tickets survive category removal.
- Unique resolved-ticket counts for each staff member over a rolling 90-day period and audit-log viewer.
- Cases with primary/related/duplicate report relationships, ID/title search and multi-select attachments, removals, Discord-ID players and auto-linked staff-to-player outreach.
- Linked-case notice visible to ticket staff; case contents remain permission-restricted.
- Supplied 18 allowlist questions and community rules, including property-robbery guidance; searchable/expandable rules and management editor.
- Application question editor: add/remove, answer types, required flags, minimum lengths and no per-answer maximum. Overall HTTP requests have a 20 MB ceiling.
- Drafts saved per account/form in the browser; live answer character counters.
- Submission timestamp, previous attempts, last rejection reason, complete review decision history.
- Applications open/closed controls, dashboard availability and server-side submission restrictions.
- Approved applications block repeat submission. An allowlist applicant must actually receive and then lose the Allowlist role before reapplying. Discord role changes refresh within 60 seconds; a failed role check fails closed.
- Supplied acceptance/denial response templates. Management adds/edits/removes templates. Reviewers can combine several per answer or final decision, edit the text, save feedback and queue DMs.
- Reviewer DM-service health indicator. This tests Discord REST reachability, not the Discord client's green presence indicator.
- Allowlisted, Non Allowlisted, App Reviewer, Support, Admin and Management groups; custom groups, additive role mappings and granular action permissions.
- Optional Discord OAuth, verified account relinking with stable panel identity, bans and tickets retained across relinks. An already-owned Discord cannot be merged silently.
- Optional bot DMs for ticket responses/participants and application feedback/decisions, exclusion role IDs, persistent queue and bounded retry/backoff.
- Player notes, bans and appeal eligibility dates; backend appeal-date enforcement and live FiveM kick/ban/unban bridge resource included.

## Discord setup

Copy `.env.example` to a local `.env` or set variables in Codespaces secrets/your hosting environment. Local `.env` values are loaded automatically without overriding the real environment. Set `DEMO_MODE=false` for real operation, a stable random `SESSION_SECRET`, and HTTPS `PUBLIC_URL`. Configure `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`, `DISCORD_GUILD_ID` and optionally `DISCORD_BOT_TOKEN`.

OAuth redirect: `PUBLIC_URL/auth/discord/callback` (or `DISCORD_REDIRECT_URI`). Scopes: `identify guilds.members.read`. Users must belong to the guild. Management → Discord & FiveM maps Discord role IDs to panel groups, sets the Allowlist role, and configures excluded notification roles. Tokens stay in environment variables, never Git or the configuration editor.

Bootstrap management by configuring `BOOTSTRAP_MANAGEMENT_ROLE` to a Discord role ID before first real sign-in (see below). Demo mode permits role selection, so never expose it publicly.

Account → Verify and link a different Discord uses OAuth with the old panel session. Deauth removes Discord and permissions; keep that session open to link another Discord. Management assistance is needed if both the old session and Discord account are lost. New accounts cannot claim an existing linked profile without verification. Platform-wide duplicate-person detection is not possible: genuinely separate Discord identities cannot be identified as the same human automatically.

## FiveM resource

1. Copy `fivem/reidyy_bridge` to the FiveM resources folder.
2. In `server.cfg`, set a strong secret with `set reidyy_bridge_token "..."`, then `ensure reidyy_bridge`.
3. Set `FIVEM_BRIDGE_URL=http://YOUR_PRIVATE_SERVER:30120/reidyy_bridge/` and matching `FIVEM_BRIDGE_TOKEN` on the panel. Use private networking or an authenticated HTTPS reverse proxy.
4. Kick/ban by Discord ID from Players & bans. The bridge uses the server's `discord:` identifier. Players must have a Discord identifier for matching and reconnect ban enforcement.
5. Bridge bans persist in the resource's local `bans.json`; retain that file across resource upgrades. Panel-created live bans carry appeal dates. Revoking a live ban calls the bridge unban action before clearing the panel record. Locally recorded bans do not themselves ban a player in FiveM.

## Optional AI provider

No score is fabricated. Without `AI_CHECK_URL`, the checker reports “Not scored”. An optional trusted adapter can accept `POST {"text":"answer"}` with `Authorization: Bearer AI_CHECK_TOKEN` and return `{"score":0..100}`. The UI marks a provider score **above 65** in red, with a warning that it is an estimate and requires human review. There is no automatic rejection or ban. Provider access and external text processing must be configured intentionally.

## Known verification limits

Backend workflows have automated tests. Real Discord OAuth, role changes, DM delivery and account relinking need testing with your guild and credentials. The FiveM resource needs in-server verification; no game server was available during implementation. Browser behavior has syntax/runtime smoke checks, not a complete browser end-to-end suite. The original hosted Site is not modified by this repository.

For production, use HTTPS, a managed reverse proxy and backups. This standard-library HTTP server is intended for controlled testing and small deployments, not an independently security-audited production service. Secrets, member data, local bans and the database are excluded from Git.


## Community portal v3 update (current)

See **FEATURES.md** for the complete specification mapping and integration boundaries. The sections below describe the current encrypted-storage setup and migration procedure.

### Install and launch

Python 3.11+ and the cryptography package are now required:

```sh
pip install -r requirements.txt
HOST=0.0.0.0 python3 server.py
```

Codespaces installs requirements via its devcontainer setup. Rebuild an existing container or install requirements manually. Keep port 8000 private in demo mode. A local `.env` file is now loaded automatically (real environment variables take precedence). `RPANEL_*` host/port/URL aliases and `DISCORD_APP_TOKEN` are accepted for compatibility with your other setup. No uploaded credentials are committed.

Live mode requires a unique SESSION_SECRET of at least 32 characters. Discord redirect defaults to `PUBLIC_URL/auth/discord/callback`; `DISCORD_REDIRECT_URI` may override it. A bot token, guild ID and enabled **Server Members Intent** are required for listing all guild members. The bot requires **Manage Roles** and must be above every role it adds/removes. Configure target-role lockouts and allowed approval/removal role IDs in Management → Application forms.

### Encrypted persistence and migration

New default database: **rpanel_secure.db**. Its on-disk schema contains an `encrypted_kv(k, v_enc, updated_at)` table. Values are Fernet-encrypted snapshots of logical SQL tables. Runtime operations use an in-memory SQL database protected by serialized transactions. Disk writes contain ciphertext, including persistent members, sessions, records and jobs. This design is single-process; do not run multiple server workers. POSIX uses an exclusive lock; on Windows, ensure one process manually.

Set **RPANEL_MASTER_KEY** or retain the generated **.rpanel_master.key**. Back up the database and key separately; losing the key makes data unrecoverable. Do not delete the key to fix a decryption error. Bad keys fail closed. Keys and `.db` files are excluded from Git.

For an existing database from this GitHub project's older plaintext build, stop the server, back it up, then run:

```sh
python migrate_legacy.py data.sqlite3 rpanel_secure.db
```

The migration never edits its source and refuses an existing target. On first v3 startup, new configuration fields and granular permissions are added. This tool does **not** import the different encrypted collection schema described by the other AI project; see FEATURES.md.

### New operations

- Refresh Portal rechecks the current member and cached portal data. Permitted staff can Sync Guild; the background interval is GUILD_SYNC_SECONDS (minimum 60).
- Escalated tickets are restricted to their target staff group and the ticket participants. Closure requires a reason. Approved appeals lift matching bans, including a confirmed bridge unban for live bans.
- DM notifications and role/webhook jobs are persistent with bounded retry/backoff. Sent DMs shows the actual queue state. “DM service online” checks Discord REST, not gateway presence.
- Webhook toggles store only event names. Configure matching secret URLs in environment variables such as WEBHOOK_TICKET_CLOSED, WEBHOOK_TICKET_ESCALATED, WEBHOOK_APPLICATION_ACCEPTED, WEBHOOK_APPLICATION_REJECTED and WEBHOOK_APPEAL_CREATED.
- Live server uses the supplied FiveM bridge status action when no TXADMIN_STATUS_URL is configured. An optional authenticated adapter can return `{online,name,players,maxPlayers,uptime,cpu,memory,members}`. Each member may include `discordId`, `name`, `license` and `txAdmin:{playtime,warns,bans,banHistory,lastSeen}`. Only known fields are retained. This is an adapter contract, not an assertion that txAdmin exposes those endpoints natively.

### Tests

```sh
python -m unittest discover -s tests -v
node --check public/workflows.js
node --check public/portal.js
```

Backend tests include encrypted persistence/wrong-key rejection, serialized concurrent replies, CSRF, session revocation, closure reasons, escalation isolation, appeals, member metadata preservation and approval-role jobs. Discord and FiveM integration tests use mocks; real credentials/server verification remains necessary.
