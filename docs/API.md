# API Reference

Base URL: `/api`. The interactive documentation, generated from the code, is at `/api/docs/` (Swagger)
and `/api/redoc/`; the OpenAPI schema is at `/api/schema/`. In production these are admin-only.

Authentication: `Authorization: Bearer <access token>`. The refresh token is an HttpOnly cookie
sent only to `/api/auth/`. "Policy" means the file access policy in ARCHITECTURE.md §7.

## Response format

```json
{ "success": true,  "message": "OK", "data": { } }
{ "success": false, "message": "Validation failed.", "error_code": "VALIDATION_ERROR", "errors": { "age": ["..."] } }
```

Lists are paginated with `?page=` and `?page_size=` (maximum 100) and return
`data: {results, count, page, page_size, total_pages}`.

| Status | error_code | Meaning |
|---|---|---|
| 400 | VALIDATION_ERROR | Field errors in `errors` |
| 401 | AUTHENTICATION_REQUIRED, AUTHENTICATION_FAILED, TOKEN_INVALID | Missing credentials, wrong credentials, expired or revoked token |
| 403 | PERMISSION_DENIED, POLICY_BLOCKED, ACCOUNT_LOCKED, ACCOUNT_DISABLED | Role, data-protection policy, lockout, deactivated |
| 404 | NOT_FOUND | Doesn't exist, or belongs to someone else |
| 405 | METHOD_NOT_ALLOWED | For example, editing the audit log |
| 409 | INVALID_STATE | For example, resolving an already resolved alert |
| 413 / 415 | FILE_TOO_LARGE / UNSUPPORTED_FILE_TYPE | Upload rejected |
| 429 | THROTTLED | Rate limit |
| 503 | MODEL_UNAVAILABLE | No active persona model |
| 500 | SERVER_ERROR | Generic message; details only in server logs |

## Endpoints (49)

| Method | Path | Access | Purpose |
|---|---|---|---|
| PUT | `/api/auth/change-password/` | User | Change password; signs out other sessions |
| POST | `/api/auth/login/` | Public | Sign in with username or email; sets refresh cookie |
| POST | `/api/auth/logout/` | Cookie | Revoke refresh token, clear cookie |
| GET | `/api/auth/me/` | User | Current user |
| PATCH | `/api/auth/profile/` | User | Update own profile |
| PUT | `/api/auth/profile/` | User | Replace own profile |
| POST | `/api/auth/register/` | Public | Create an account (role is always User) |
| POST | `/api/auth/token/refresh/` | Cookie | Rotate refresh token, new access token |
| GET | `/api/users/` | Admin | List users (role, is_active, search) |
| GET | `/api/users/{id}/` | Admin | User detail |
| PATCH | `/api/users/{id}/` | Admin | Change role / active status (not own) |
| POST | `/api/users/{id}/unlock/` | Admin | Unlock account |
| GET | `/api/personas/labels/` | User | Active model's personas |
| PATCH | `/api/personas/labels/{id}/` | Admin | Rename persona / colour |
| GET | `/api/personas/me/` | User | My latest persona |
| GET | `/api/personas/models/` | Admin | Model versions with metrics |
| POST | `/api/personas/models/{id}/activate/` | Admin | Activate a model version |
| GET | `/api/predictions/` | User (own) / Admin (all) | History: search, persona, date_from, date_to |
| POST | `/api/predictions/` | User | Predict persona (throttled) |
| GET | `/api/predictions/export/` | User (own) / Admin | CSV export (audited, bulk-export rule) |
| GET | `/api/predictions/stats/` | User (own) / Admin | Totals by persona and day |
| GET | `/api/predictions/{id}/` | Owner / Admin | Prediction detail |
| GET | `/api/recommendations/` | User | Recommendations for my persona |
| GET | `/api/activities/` | User (own) / Admin | Activity log: action, severity, dates, search |
| GET | `/api/activities/{id}/` | Owner / Admin | Activity entry |
| GET | `/api/alerts/` | User (own) / Admin | Alerts: severity, status, type, dates, search |
| GET | `/api/alerts/stats/` | User (own) / Admin | Open alerts by severity, totals by status |
| GET | `/api/alerts/{id}/` | Owner / Admin | Alert detail |
| POST | `/api/alerts/{id}/acknowledge/` | Admin | NEW -> ACKNOWLEDGED |
| POST | `/api/alerts/{id}/resolve/` | Admin | -> RESOLVED (note required) |
| GET | `/api/security/behavior/me/` | User | My behaviour indicators |
| GET | `/api/security/behavior/{id}/` | Admin | A user's indicators + anomaly score |
| GET | `/api/security/events/` | Admin | Security events: type, severity, status, dates |
| GET | `/api/security/events/{id}/` | Admin | Event detail |
| PATCH | `/api/security/events/{id}/` | Admin | Change investigation status |
| GET | `/api/security/rules/` | Admin | Detection rules |
| GET | `/api/security/rules/{id}/` | Admin | Rule detail |
| PATCH | `/api/security/rules/{id}/` | Admin | Tune threshold, window, cooldown, severity, on/off |
| GET | `/api/files/` | User | Files you may see |
| POST | `/api/files/` | User | Upload (multipart: file, sensitivity, description) |
| DELETE | `/api/files/{id}/` | Policy | Soft delete |
| GET | `/api/files/{id}/` | Policy | File detail |
| PATCH | `/api/files/{id}/` | Policy | Change sensitivity / description |
| GET | `/api/files/{id}/download/` | Policy | Download (integrity-checked, audited) |
| GET | `/api/dashboard/charts/` | User | Chart series (?days=1-365) |
| GET | `/api/dashboard/recent-activity/` | User | Latest activity |
| GET | `/api/dashboard/recent-alerts/` | User | Latest alerts |
| GET | `/api/dashboard/summary/` | User | Stat cards (system for admins) |
| GET | `/api/health/` | Public | Liveness + database check |

Rate limits: anonymous 60/min, authenticated 600/min, login 10/min, register 5/min, prediction 60/min, upload 30/hour.
