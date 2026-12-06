# Frontend (Phase 3)

React 18 + TypeScript + Vite + Tailwind CSS + React Router + Axios + Recharts + Lucide.

## 1. Design system

The visual design is carried over from the team's earlier prototype (`fyp_project`). Its CSS
classes were re-implemented as Tailwind tokens and utilities, so the look is the same while the
pages now run on the real API.

| Element | Prototype source | Implementation |
|---|---|---|
| Font | `Segoe UI, Arial` | `fontFamily.sans` |
| Page background | `#f4f7fb` | `canvas` token |
| Sidebar | `linear-gradient(180deg, #0f172a, #111827, #1e293b)`, 260 px, collapsible to 90 px | `.gradient-sidebar` in `DashboardLayout` |
| Active / hover link | `linear-gradient(135deg, #2563eb, #3b82f6)` with blue glow | `.gradient-active`, `shadow-glow` |
| Top bar | Floating white bar, 18 px radius, blur, soft shadow | `rounded-panel shadow-topbar backdrop-blur-md` |
| Cards | 20 px radius, 22 px padding, `0 12px 28px rgba(15,23,42,.07)` | `.card`, `Panel` |
| Stat cards | Muted title, 30 px bold value, subtitle, lift on hover | `StatCard` |
| Buttons | Blue / green / red gradients, 12 px radius, `translateY(-2px)` on hover | `Button` variants, `.lift` |
| Badges | Pill; low green, medium amber, high red | `Badge` (critical = solid red) |
| Tables | `#f8fafc` bold header, `#f8fbff` row hover | `DataTable` |
| Login | Full-screen blue gradient with radial glows, 420 px white card, 24 px radius | `AuthLayout` |
| Landing | Dark-blue hero, glass feature cards, Admin (red) / User (green) buttons | `HomePage` |
| Dark mode | `body[data-theme="dark"]` variables | CSS variables in `index.css`; Tailwind `darkMode` selector |
| Motion | framer-motion entrances and hover lifts | CSS keyframes (`fade-up`, `slide-in`, `pop-in`); no extra dependency; disabled for reduced motion |

Changes from the prototype, with reasons:

- **Demo credentials box removed.** Hard-coded demo passwords don't belong in a system with real
  authentication.
- **Admin/User login use the same endpoint.** The server decides the role. Signing in on the
  "wrong" page just lands the user on the panel their real role allows.
- **Every top-bar control does something.**
  - Search jumps to a page by name.
  - The bell shows the real count of unresolved alerts and opens Alerts.
  - The theme toggle and sidebar collapse are remembered between visits.
- **Labels are kept on form fields.** The prototype used placeholders only. Visible labels are
  kept for accessibility, and placeholders are added alongside them.
- **Persona Prediction copy corrected.** The landing card now describes customer spending
  segmentation, which is what the model does.

Routes for the public pages: `/` (landing), `/admin-login`, `/user-login`, `/register`. `/login` is
kept as a neutral sign-in page and is used by session-expiry redirects.

## 2. Structure

```text
src/
├── api/            client.ts (JWT + refresh), errors.ts, one module per backend area
├── types/          api.ts (envelope, pagination), models.ts (every entity)
├── context/        AuthContext (session), ToastContext (feedback)
├── hooks/          useAsync, usePaginatedList, useDebounce
├── routes/         AppRoutes (code-split pages), guards (Protected/Admin/Guest)
├── layouts/        AuthLayout, DashboardLayout, navigation
├── components/
│   ├── ui/         Button, Field (+Select/TextArea/Filter*), Panel, PageHeader, Badge, Modal,
│   │               ConfirmDialog, DataTable, Pagination, FilterBar, StateViews
│   ├── domain/     status badges, StatCard, SeverityStrip, CertaintyMeter,
│   │               PasswordStrengthMeter, FileDropzone, UserCell
│   └── charts/     ChartPanel, DonutChart, TrendChart, CategoryBarChart
├── pages/          auth/, predictions/, admin/, Dashboard, Activity, Alerts, Files, Settings
└── __tests__/
```

**State.** React Context holds the session only. Everything else is page-local, via `useAsync` and
`usePaginatedList`: filter changes reset to page 1, search is debounced, and stale responses are
discarded.

**Tokens.** The access token is held in memory. The refresh token is an HttpOnly cookie. A 401
triggers one shared refresh and a retry; if the refresh fails, the session is cleared.

**Roles in the UI.** Admin routes and actions are hidden from users, but that is presentation only.
The backend enforces every permission.

## 3. Page → API map

| Page | Endpoints |
|---|---|
| Login / Register | `POST auth/login/`, `POST auth/register/` |
| (session) | `POST auth/token/refresh/`, `GET auth/me/`, `POST auth/logout/` |
| Dashboard | `GET dashboard/summary/`, `dashboard/charts/?days=`, `dashboard/recent-activity/`, `dashboard/recent-alerts/`, `alerts/stats/` |
| Predict persona | `GET personas/labels/`, `POST predictions/` |
| Prediction history | `GET predictions/` (search, persona, date_from, date_to), `GET predictions/export/` |
| Activity | `GET activities/` (search, action, severity, date_from, date_to) |
| Alerts | `GET alerts/`, `GET alerts/{id}/`, `POST alerts/{id}/acknowledge/`, `POST alerts/{id}/resolve/` |
| Protected files | `GET/POST files/`, `GET files/{id}/download/`, `DELETE files/{id}/` |
| Settings | `PATCH auth/profile/`, `PUT auth/change-password/`, `GET security/behavior/me/` |
| Admin overview | `GET dashboard/summary/`, `security/rules/`, `personas/models/` |
| Users | `GET users/`, `PATCH users/{id}/`, `POST users/{id}/unlock/`, `GET security/behavior/{id}/` |
| Security events | `GET security/events/`, `PATCH security/events/{id}/` |
| Detection rules | `GET security/rules/`, `PATCH security/rules/{id}/` |
| Persona models | `GET personas/models/`, `POST personas/models/{id}/activate/`, `PATCH personas/labels/{id}/` |

## 4. Contract details fixed by the frontend (backend must match)

The exact shapes are in `src/types/models.ts`. These details go beyond ARCHITECTURE.md §5.

- **Login.** `POST auth/login/` takes `{identifier, password}` and returns `{access, user}`. It
  sets the refresh cookie. Error codes are `AUTHENTICATION_FAILED`, `ACCOUNT_LOCKED` and
  `ACCOUNT_DISABLED`.
- **Refresh.** `POST auth/token/refresh/` takes an empty body and returns `{access}`. The refresh
  token comes from the cookie only.
- **Register.** `POST auth/register/` takes `confirm_password`. Duplicate username/email errors
  come back as field errors (`errors.username`, `errors.email`).
- **Users.** `User` includes `is_locked` (computed) and `created_at` (from `date_joined`). The
  `users/` list is filterable by `role` and `is_active`, and orderable by `date_joined`.
- **Personas.**
  - `GET personas/labels/` returns `{model_version, feature_names, labels[]}` for the active model.
  - With no active model it returns 503 `MODEL_UNAVAILABLE`, and `POST predictions/` returns the
    same.
- **Predictions.**
  - `Prediction.persona` is `{key, label, color}`.
  - `Prediction.input` is nested.
  - `confidence` is the assignment certainty.
  - `recommendations` is included on the create response.
  - The `persona` filter takes a label `key`.
- **Models.** `ModelVersion` includes `davies_bouldin` and nested `labels`.
- **Alerts.**
  - `alerts/stats/` returns `{open_by_severity, by_status}`, where open means NEW + ACKNOWLEDGED.
  - `resolve` requires a non-empty `resolution_note`.
- **Files.**
  - `ProtectedFile` includes `can_download` and `can_delete`, computed per requesting user from the
    sensitivity policy. The UI only hides buttons; the API still enforces access.
  - Uploads are multipart with the fields `file`, `sensitivity` and `description`.
- **Dashboard.**
  - `dashboard/summary/` returns `scope` (`system` | `personal`). `total_users` and `active_users`
    are null for personal scope.
  - `open_alerts` counts NEW + ACKNOWLEDGED alerts.
  - `suspicious_activities` counts HIGH and CRITICAL activities.
- **Behaviour.** `BehaviorProfile` returns `{user, window_hours, indicators{…}, anomaly_score | null, flags[]}`.

## 5. Tests

`src/__tests__/`:

- `validation`, `format` and `errors`: pure logic.
- `forms`: registration and prediction validation, login messages.
- `Pagination`, `guards` (redirects, admin gate) and `LoginPage` (validation, locked account):
  component tests using Testing Library.

Run with `npm test`.

## 6. Verification status (Phase 3)

| Check | Where | Result |
|---|---|---|
| Strict TypeScript over all app code (~4,100 lines) | Sandbox, TypeScript 6 with local type stubs for external libraries | 0 errors |
| Module graph, JSX, code splitting | Sandbox, esbuild bundle (libraries external) | Builds; 14 page chunks |
| Logic tests (validation, format, errors, forms) | Sandbox, Vitest stand-in | 23/23 pass |
| `npm run build` with the real dependency types | **Your machine** | Pending |
| Component tests (jsdom + Testing Library) | **Your machine** | Pending |
| Visual check against the prototype at 1920 / 1440 / 1280 / tablet / phone, light and dark | **Your machine** (needs Tailwind build) | Pending |

Until the backend endpoints exist (Phases 4–13), pages show their error states ("Couldn't load
this data" with a retry button). This is expected. No page contains mock data.
