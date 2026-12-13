# Community portal implementation checklist

This maps the supplied 11-section specification to the current code. “Integration” means implemented but requires the corresponding real service/configuration; it is not evidence of successful live operation.

| Requirement | Implementation |
|---|---|
| Discord OAuth, callback, state validation | Implemented; /auth/discord/callback plus legacy callback alias. Integration verification required. |
| Sign out, signed sessions | Signed cookies, encrypted server session registry, CSRF tokens, logout revocation. |
| Refresh Portal and role refresh | Dashboard navigation control, current-member role refresh, permitted full-guild refresh. |
| Six baseline roles and role combinations | Implemented with additive granular permissions and management-controlled mappings. |
| Target-role reapplication lockout | Per-form target-role configuration, approval lock, actual allowlist role removal tracking. |
| Six dashboard cards | Implemented in existing design. |
| Dynamic forms and minimums | Visual editor, required/type flags, no per-answer maximum. Request transport ceiling remains 20 MB. |
| Application search/status/type filters | Implemented; ID, applicant and form type search. |
| AI scores/check support | Optional external provider adapter. No fabricated score. Provider >65 flag requires human review. |
| Stackable presets/editable feedback | Supplied presets, per-answer/final editable boxes, multi-select plus quick append buttons. |
| Approval/denial DMs | Persistent notification queue and editable templates. Bot configuration required. |
| Automatic Discord role add/remove | Management-approved role IDs only, queued retries and job status. Bot Manage Roles and suitable role hierarchy required. |
| Form availability | Staff-scoped toggles and server-side closure enforcement. |
| Ticket queue stats/filter pills | Open, claimed, unclaimed, mine, resolved and escalated; 90-day unique completion counts. |
| Ticket search/history/badges/replies | Implemented. |
| Player/staff-to-player creation | Guild search picker and manual Discord ID/name label; case outreach linked automatically. |
| Prefilled templates/category management | Visual category/icon/template editors. |
| Claim/assignment/escalation | Implemented; escalation can restrict access to Admin/Management. |
| Required closure reason/DM | Implemented and backend-enforced. |
| Internal notes and evidence types | Implemented, private notes omitted from unauthorised responses. |
| Participants/direct case linking | Implemented. |
| Case title/priority/summary/status | Implemented; case URL copy plus access-checked direct links. |
| Case notes/media/staff/linked tickets | Implemented. |
| Live server status/metrics/moderation | Authenticated FiveM bridge telemetry and moderation. Native txAdmin-specific stats require a documented authenticated JSON adapter, not invented txAdmin endpoints. |
| Guild search/manual/periodic sync | Paginated sync; name/tag/ID/role/license search; preserves moderation and prior server metadata. |
| Profile inspector | Roles, identifiers, notes, moderation, bans, ticket/case links. Server stats shown only when supplied by bridge/adapter. |
| Rulebook and editor | Search, add/edit/reorder/delete; supplied rules retained. |
| Ban appeal submission/review | Ban reference/reason/statement, eligibility dates, duplicate-pending guard, required decision reason. Approval revokes matching active ban, with live unban confirmation where applicable. |
| Branding/themes/maintenance | Name, eyebrow, logo/signature URLs, standard/Easter/Halloween/Christmas/New Year, banner mode. |
| AI/webhook/DM controls | Visual settings, environment-only webhook secrets, persisted retry jobs. |
| Discord status/sent DM search | DM REST-service reachability; queued/sent/excluded/failed logs. This is not Discord gateway presence. |
| Groups/permission matrix | Visual group CRUD and granular permissions; protected Management access. |
| Forms/categories/review presets | Visual management editors. |
| DM templates | Ticket closed, application accepted/denied and participant/reply templates. |
| Audit log | Chronological actor/action/target log. |
| Encrypted SQLite | Fernet encrypted_kv table; all logical table snapshots encrypted. Secrets loaded from local .env/environment. |

## Boundaries requiring configuration or separate verification

- Discord OAuth, real guild membership syncing, role changes, DM delivery and account relinking must be exercised with the actual guild and credentials.
- FiveM Lua bridge must be tested in a real server. CPU/memory/warn histories are not fabricated; supply these via the configured adapter if needed.
- Encryption protects stored data; it does not independently certify a public deployment as secure. Run one backend process and use HTTPS, backups and an appropriate reverse proxy.
- The other AI's encrypted_kv **collection layout** is not identical to this repository's encrypted logical-table snapshots. Pointing at that file is refused rather than silently resetting/importing it. A dedicated mapping import needs representative source records and its encryption key provided locally.
- Full browser end-to-end and live FiveM tests have not been run. Automated backend tests and frontend runtime smoke checks cover the local rebuild.
