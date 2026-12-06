# Activity Monitoring and Data Leakage Prevention — Implementation Notes

Design: ARCHITECTURE.md §8. Code: `backend/data_protection/engine.py`, `behavior.py`,
`backend/activity/middleware.py`.

## How a detection happens

```mermaid
flowchart LR
    A[Action] --> B[record_activity<br/>append-only ActivityLog]
    B --> C[engine.on_*<br/>load enabled rule]
    C --> D{count in window<br/>>= threshold?}
    D -- no --> Z[done]
    D -- yes --> E{same rule + subject<br/>inside cooldown?}
    E -- yes --> F[hit_count += 1] --> Z
    E -- no --> G[SecurityEvent + raise<br/>activity severity]
    G --> H[Alert, unless the rule is audit-only]
    G --> I[Action: lock / revoke / block]
```

## Where each rule is wired

| Rule | Trigger point | Action |
|---|---|---|
| FAILED_LOGIN_BURST | `LoginView` after each failed sign-in | Per account: lock for `lock_minutes`. Per IP (unknown accounts): alert only. |
| UNAUTHORIZED_BURST | `UnauthorizedRequestMiddleware` on 401/403/429 responses | Alert |
| TOKEN_REUSE | `TokenRefreshView` when a revoked refresh token is presented again | Revoke all of the user's sessions, alert |
| BULK_EXPORT | Prediction CSV export | Alert |
| CONFIDENTIAL_DENIED / HIGHLY_CONFIDENTIAL_DENIED | File detail/download/edit/delete denied by the file policy | Request already blocked by policy; HIGH / CRITICAL alert |
| SENSITIVE_ACCESS_AUDIT | Authorised download of a highly confidential file | Security event only (no alert) |
| EXCESSIVE_DOWNLOADS | Every download | Alert; optionally blocks further downloads (`block_during_window`) |
| SUSPICIOUS_UPLOAD | Rejected upload (disguised type, or a copy of a more sensitive file), or upload volume | Alert |
| ABNORMAL_ACTIVITY | `manage.py run_behavior_analysis` (schedule hourly) | Alert |

## Decisions worth explaining in the viva

- **What the middleware doesn't count.** Rejected requests are counted per user, or per IP for
  anonymous clients. Two cases are deliberately excluded:
  - *Expired access tokens (`TOKEN_INVALID`).* The frontend refreshes these automatically, and a
    dashboard fires several requests at once. Counting them would lock out normal users every 15
    minutes.
  - *Anonymous session-restore calls on page load.* Every visitor's browser makes one.
- **Refresh-token reuse has a 10-second grace period.** Two browser tabs refreshing at the same
  moment is normal. The same revoked token arriving later is treated as theft, so every session of
  that user is revoked.
- **Detection fails open, blocking does not.** If the engine itself errors, the error is logged and
  the user's request continues. Blocking a confidential file is decided by the file access policy
  *before* the engine runs, so an engine error can never let a blocked download through.
- **Cooldown.** Repeats of the same rule for the same subject (and resource) inside
  `cooldown_minutes` only increase `hit_count` on the existing event. One attacker produces one
  alert, and the event shows how many times it recurred.
- **Anomaly score.** A z-score of the user's last hour against *their own* 14-day hourly baseline
  (zero hours included). The standard deviation has a floor of 0.5, so a perfectly regular user
  doesn't produce infinite scores. There is no score until 7 days of history exist.
- **Rules are data, not code.** Thresholds, windows, cooldowns, severity and on/off live in the
  `DetectionRule` table. Changes apply on the next request and are audited, including who changed
  them.

## Protected files (Phase 11)

Code: `backend/files/validators.py`, `storage.py`, `policy.py`, `services.py`.

**Upload checks, in order.** Any failure rejects the file before it is stored:

1. The file isn't empty and is within the size limit (413 on failure).
2. The extension is on the allow-list.
3. The first bytes aren't an executable or script signature (MZ, ELF, Mach-O, `#!`).
4. The magic bytes match the extension (`%PDF-`, PNG, JPEG, ZIP).
5. `.docx`/`.xlsx` must be real Office documents. The ZIP directory is read (never extracted) and
   must contain the format's main part. Macros (`vbaProject.bin`) and embedded executables are
   refused.
6. `.txt`/`.csv` must be UTF-8 text with no NUL bytes.
7. The display name is sanitised:
   - path components are stripped (`../`, `C:\`),
   - control and bidirectional characters are removed (blocking the `rep‮fdp.exe` trick),
   - leading dots are removed.

**Leak check on upload.** The file's SHA-256 is computed before storing. If the same content already
exists with a **higher** sensitivity, a non-admin upload is blocked (403) and raised as a
`SUSPICIOUS_UPLOAD` event. This stops a confidential file being re-uploaded as "public" to make it
readable by everyone.

**Storage.**
- Files are kept under `PROTECTED_FILES_ROOT`, outside any web-served folder, as
  `<year>/<month>/<uuid4><ext>`, opened in exclusive-create mode with owner-only permissions.
- The original name is display-only.
- Every access resolves the stored relative path and checks it is still inside the root.

**Access policy** (`policy.py`, the single source of truth):

| Sensitivity | Listed / view / download | Edit / delete |
|---|---|---|
| Public, Internal | any signed-in user | owner, admin |
| Confidential | owner, admin | owner, admin |
| Highly confidential | owner, admin | admin only |

- **Declassification is admin-only.** Lowering the sensitivity of a Confidential or Highly
  confidential file would widen who can read it.
- **Hidden from lists, caught on direct access.** Other users' confidential files are not listed.
  A direct attempt by ID is recognised (not a silent 404), blocked, logged and raised as a HIGH or
  CRITICAL alert.

**Download.** Every download goes through these steps, in order:

1. Policy check.
2. Quarantine check.
3. Optional download pause (EXCESSIVE_DOWNLOADS with `block_during_window`).
4. **Integrity check.** The SHA-256 is recomputed and must match. A modified, missing or relocated
   file is quarantined instead of served.
5. Streamed as an attachment with `nosniff` and `no-store` headers.

**Delete is soft.** The row and bytes are kept for the audit trail, and the file disappears from the
application.

## Honest limits

- **What it can't see.** The engine detects and blocks defined behaviours *inside this application*.
  It can't see screenshots, copying of data after an authorised download, or exfiltration through
  other channels.
- **Weak spots of the per-IP rule.** A single shared IP (office NAT) looks like one client, and a
  distributed attack across many IPs stays under the threshold.
- **Thresholds need tuning.** They trade false alarms against missed detections, and would need
  adjusting against real traffic.
