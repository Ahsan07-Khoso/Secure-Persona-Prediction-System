# Security Audit (Phase 16)

Each control lists where it is implemented and what proves it. "Test" means an automated test in
the repository; tests marked † ran in the build sandbox, and the rest run with `pytest` / `npm test`
on a machine with the dependencies installed.

## Fixes made during the audit

| # | Finding | Fix |
|---|---|---|
| 1 | Behind Nginx, DRF's rate limiter would have keyed every anonymous client by the proxy's IP, so one attacker could exhaust the login limit for everyone and the limit wouldn't stop them | `NUM_PROXIES` now follows `TRUSTED_PROXY_COUNT`, the same trust setting used for IP logging |
| 2 | Django's own admin site has a separate login that bypasses the lockout rule and the audit trail | `ENABLE_DJANGO_ADMIN` (on in development, **off in production**); the React admin panel is the supported interface |
| 3 | API documentation was public in every environment | Swagger/ReDoc/schema are admin-only in production |
| 4 | An inline `<script>` in `index.html` prevented a strict Content Security Policy | Moved to `public/theme-init.js`; `deploy/nginx.conf` sets `script-src 'self'` |
| 5 | Missing production headers | `SECURE_CROSS_ORIGIN_OPENER_POLICY`, HttpOnly session and CSRF cookies, plus CSP, HSTS and Permissions-Policy in Nginx |
| 6 | **Pre-account takeover through social sign-in:** someone could register another person's address (never verified), and when the real owner later signed in with Google the account was linked while the squatter's password still worked | On linking a provider-verified email to an *unverified* local account, its password is made unusable, 2FA is removed and every session is revoked (`accounts/social_views.py`, tested) |
| 7 | Resend-verification and forgot-password could be used to flood one inbox (the IP rate limit doesn't stop requests from many IPs) | A per-address cooldown of 60 s on top of the IP limit; the response stays identical, so it reveals nothing (`notifications.services.recently_sent`, tested) |

## Automated scans (in the sandbox)

| Scan | Result |
|---|---|
| Raw SQL (`.raw`, `.extra`, `cursor.execute`) | Only the constant `SELECT 1` health check. All other access uses the ORM (parameterised) |
| Hard-coded secrets and demo passwords | None. Keys come from `.env`; `seed_demo` requires a password argument |
| Frontend HTML injection sinks (`dangerouslySetInnerHTML`, `innerHTML`, `eval`) | None. React escapes all rendered values |
| Tokens in browser storage | None. `localStorage` holds only theme and sidebar preferences |
| Internal paths in API output (`storage_path`, `artifact_dir`, `secure_filename`) | Never serialised (tests check responses) |
| Debug leftovers (`print`, `console.log`, `breakpoint`) | None outside CLI commands |
| Undefined names and unused imports (AST check) | One unused import fixed; no undefined names |
| Frontend ↔ backend contract | 44/44 calls routed, 0 missing fields |

## Controls

| Area | Control | Implementation | Evidence |
|---|---|---|---|
| Passwords | PBKDF2-SHA256 hashing; length, common-password, numeric and similarity validators | Django auth, `AUTH_PASSWORD_VALIDATORS` | `test_password_is_hashed_never_plaintext`, `test_register_enforces_password_policy` |
| Sign-in | Same error and timing for an unknown user and a wrong password | `accounts/views.py` `LoginView` (dummy hash) | `test_wrong_password_and_unknown_user_look_identical` |
| Brute force | Rate limit (10/min) plus lockout after 5 failures, and per-IP detection | `ScopedRateThrottle`, `engine.on_failed_login` | `test_fifth_failure_locks_account_and_raises_alert`, `test_failures_across_unknown_accounts_from_one_ip` |
| Tokens | Access token 15 min in memory; refresh token 7 days, HttpOnly, SameSite=Strict, path `/api/auth/`, rotated and blacklisted | `accounts/tokens.py`, `frontend/src/api/client.ts` | `test_login_with_username_or_email_sets_httponly_cookie`, `test_refresh_rotates_and_old_token_cannot_be_reused` |
| Token theft | A replayed refresh token revokes every session (10 s grace for simultaneous tabs) | `TokenRefreshView._check_reuse`, `engine.on_token_reuse` | `test_replayed_refresh_token_revokes_every_session`, `test_simultaneous_refresh_within_grace_is_not_an_attack` |
| Session control | Logout, password change and deactivation revoke refresh tokens | `revoke_all_refresh_tokens` | `test_change_password_revokes_other_sessions`, `test_deactivation_ends_existing_sessions` |
| CSRF / origin | Bearer-token API (not CSRF-prone); the refresh endpoint rejects foreign `Origin` | `TokenRefreshView` | `test_refresh_refuses_untrusted_origin` |
| RBAC | Role read from the database, never the request; `IsAdmin` on admin routes | `common/permissions.py` | `test_role_claim_in_request_does_not_grant_admin`, `test_security_endpoints_are_admin_only` |
| Object-level access (IDOR) | Querysets filtered by owner; others' objects return 404 | `OwnedQuerysetMixin` | `test_users_see_only_their_own_predictions`, `test_other_users_entries_are_not_found` |
| Mass assignment | Explicit serializer fields; role and key are read-only | serializers | `test_register_creates_normal_user…` (role ignored), `test_profile_cannot_change_role`, `test_rename_label_keeps_key…` |
| Input validation | Serializer ranges on every write | serializers | `test_invalid_input_is_rejected` (parametrised) |
| File upload | Allow-list, size limit, magic bytes, Office structure, no macros or embedded executables, UTF-8 text, name sanitising | `files/validators.py` | † 28 validator cases |
| Path traversal | Random storage names; every access resolved and checked inside the root | `files/storage.py` | † `test_paths_outside_the_root_are_refused`, `test_tampered_storage_path_is_refused` |
| File access | Sensitivity policy, declassification admin-only, confidential files hidden from lists | `files/policy.py` | `test_list_shows_own_and_open_files_only`, `test_owner_may_raise_but_not_lower_sensitivity` |
| Leak prevention | Blocks re-upload of confidential content at lower sensitivity; blocks and alerts unauthorised access; integrity check and quarantine | `files/services.py`, DLP engine | `test_copy_of_confidential_file_cannot_be_uploaded_as_public`, `test_unauthorised_confidential_access_is_blocked_and_alerted`, `test_tampered_file_is_quarantined_not_served` |
| Download safety | `Content-Disposition: attachment`, `nosniff`, `no-store` | `download_file` | `test_owner_downloads_with_safe_headers` |
| CSV injection | Cells starting with `= + - @` are escaped | `common/csv_export.py` | `test_csv_cells_cannot_become_formulas` |
| Audit trail | Append-only model; read-only API; secrets redacted | `activity/models.py`, `common/logging.py` | `test_logs_are_append_only`, `test_audit_trail_cannot_be_modified_through_the_api`, † redaction tests |
| Error handling | Generic 500 with no stack trace or paths; JSON 404/500 outside DRF | `common/exceptions.py`, `json_404/json_500` | `test_unhandled_exception_returns_generic_500_without_details` |
| IP spoofing | `X-Forwarded-For` trusted only for configured proxies | `common/request.py` | `test_forwarded_header_ignored_without_trusted_proxy` |
| Secrets | `.env` only; `.env.example` has blanks; blank signing key falls back safely | settings | code review |
| Transport | HTTPS redirect, HSTS, secure cookies in production | `settings/prod.py`, `deploy/nginx.conf` | code review |
| Browser | CSP `script-src 'self'`, `X-Frame-Options: DENY`, `nosniff`, Referrer-Policy, Permissions-Policy | `deploy/nginx.conf`, Django settings | code review |
| Service | Gunicorn bound to localhost; systemd `NoNewPrivileges`, `ProtectSystem` | `deploy/` | code review |

## Residual risks and recommendations

- **Access tokens stay valid after revocation.** A token issued before logout or deactivation
  remains valid for up to 15 minutes (a standard JWT trade-off). Shorten `JWT_ACCESS_MINUTES` if
  that matters.
- **No antivirus scanning.** Uploads are checked structurally, not scanned. A production system
  should add ClamAV or similar before storing.
- **Shared IP addresses.** Office NAT makes many users look like one client to per-IP rules; a
  distributed attack can stay under per-IP thresholds.
- **Out of scope for the application:**
  - leakage after an authorised download (copying, screenshots),
  - insider collusion,
  - network exfiltration.
- **Dependencies.** Run `pip-audit` and `npm audit` before deployment; the sandbox had no network
  access to do so.
- **Demo data.** Remove it before any real use: `seed_demo --reset` then delete the demo users, or
  use a fresh database.
