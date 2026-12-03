# HTML Visual Mockup & Architecture Templates (`/e2e-sdlc` Phase 5.5)

Reference contract for generating `specs/<NNN-short-name>/visuals/mockups.html` and `specs/<NNN-short-name>/visuals/architecture.html` alongside their User-Facing Antigravity artifact copies via `generative_ui`.

---

## 1. Mandatory CSP & Antigravity Theme Contract

Every generated HTML file **must** obey all rules below so it renders reliably inside Antigravity's sandboxed iframe **and** remains readable if opened locally in a desktop browser from `specs/<NNN-short-name>/visuals/`:

1. **Allowlisted External Assets Only**:
   - Include **only** the allowlisted Tailwind runtime:
     ```html
     <script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>
     ```
   - Zero other external `<script>`, `<link>`, font, icon, or diagram CDNs (no Mermaid CDN, no D3/Chart.js CDN, no Google Fonts, no FontAwesome). Render all diagrams, arrows, badges, and icons using **inline SVG** and vanilla inline `<script>`.
2. **Semantic Theme Tokens & No `:root` Overrides**:
   - Use Antigravity injected CSS variables throughout HTML/Tailwind utility classes:
     - Surfaces: `--background`, `--content`, `--card`, `--sidebar`
     - Borders: `--border`, `--card-border`
     - Text: `--foreground`, `--muted-foreground`, `--placeholder`, `--code-foreground`
     - Accents & Status: `--primary`, `--primary-foreground`, `--secondary`, `--secondary-foreground`, `--accent`, `--link`, `--success`, `--warning`, `--error`
     - Series: `--chart-1` through `--chart-6`
   - **Never define `:root { ... }` color fallbacks in CSS** (as required by `generative_ui`).
   - Instead, include this tiny runtime guard at the bottom of `<script>` so opening the committed `specs/.../visuals/*.html` file directly in Chrome/Edge outside Antigravity still looks crisp without overriding Antigravity tokens inside the IDE:
     ```javascript
     (function applyStandaloneFallbackIfNeeded() {
       const cs = getComputedStyle(document.documentElement);
       if (cs.getPropertyValue("--background").trim()) return;
       const fallback = {
         "--background": "#0f172a", "--content": "#0f172a", "--card": "#1e293b",
         "--sidebar": "#111827", "--border": "#334155", "--card-border": "#334155",
         "--foreground": "#f8fafc", "--muted-foreground": "#94a3b8",
         "--primary": "#38bdf8", "--primary-foreground": "#082f49",
         "--secondary": "#1e293b", "--secondary-foreground": "#e2e8f0",
         "--accent": "#818cf8", "--success": "#22c55e",
         "--warning": "#f59e0b", "--error": "#ef4444",
         "--chart-1": "#38bdf8", "--chart-2": "#34d399", "--chart-3": "#fbbf24"
       };
       for (const [k, v] of Object.entries(fallback)) {
         document.documentElement.style.setProperty(k, v);
       }
     })();
     ```
3. **Standalone Pane vs. Inline Layout Sizing**:
   - Rich multi-tab `mockups.html` and `architecture.html` explorers (> 450px tall) are delivered as **standalone side-pane artifacts** (`ArtifactMetadata(UserFacing=true, RequestFeedback=true)` with `<body class="bg-[var(--background)] text-[var(--foreground)] antialiased m-0 p-6">` and `bg-[var(--card)] border border-[var(--border)]` cards — **no** `h-screen`, `min-h-screen`, or `100vh`).
   - Any SVG/Canvas redraw logic should listen for `window.addEventListener("themechange", render)` so live light/dark theme switches update cleanly without resetting user tab/selection state.
4. **Safe DOM Rendering**:
   - Store structured node/screen metadata in static JS objects and escape any dynamic strings before HTML insertion (or build nodes via `textContent`), preventing inline `onclick="..."` string-escaping bugs.

---

## 2. Blueprint: `mockups.html` (UI/UX Interactive Prototype)

Use when `has_ui_changes == true`. Adapt the simulated UI chrome and visual style to match the **target repository's actual UI stack and design tokens** (discovered in Phase 0 — e.g., Material 3 bottom bar/cards for Android Compose, web SaaS layout for React/HTML, or bordered terminal panels for Textual TUI).

### Required Sections & Controls
1. **Top Spec Header**:
   - Feature title + `<NNN-short-name>` badge + link labels to `spec.md` user stories (`US1..USN`).
   - **Screen / Journey Tabs**: One tab per primary screen or user flow modified/added by the feature.
   - **State Switcher**: Pill buttons toggling `Populated`, `Empty`, `Loading`, and `Error` states on the active mockup screen.
   - **Viewport / Device Switcher** *(when responsive or mobile)*: e.g., `Mobile (390px)` vs `Tablet / Desktop` container width toggle.
2. **Interactive Screen Frame**:
   - Realistic visual layout grounded in the repository's existing navigation structure, typography scale, spacing, and status badges.
   - Interactive controls (tabs, filter pills, expandable cards, primary CTA simulation) that visually demonstrate key `FR-###` interactions cleanly inside the mockup.
3. **Traceability Drawer / Footer**:
   - Maps each visible widget/action on the selected screen directly to `FR-###`, `US#`, target source file(s), and edge-case behaviors (validation, offline/error recovery, confirmations).

---

## 3. Blueprint: `architecture.html` (Solution Architecture Explorer)

Always generated for every feature (backend, frontend, full-stack, CI/workflow, CLI, or orchestrator).

### Required Views (3 Interactive Tabs)
1. **Tab 1 — `System Topology (Before vs. After)`**:
   - Toggle button switching between **Current (`Before`)** and **Proposed (`After`)** architectural layers.
   - **Inline SVG Component Diagram** (`viewBox="0 0 960 520"` responsive SVG):
     - Clear architectural swimlanes (e.g., `Clients / Triggers`, `UI / Presentation`, `Application / Domain`, `Data / Persistence`, `External APIs / CI`).
     - Visually color-code nodes by status using theme-safe borders/badges:
       - **New** (`--success` accent badge)
       - **Modified** (`--warning` accent badge)
       - **Existing / Unchanged** (`--border` / `--muted-foreground`)
     - **Click any SVG node** to update the side **Node Inspector Panel**:
       - Node name, change type (`NEW` / `MODIFIED` / `EXISTING`), exact repo file path(s), key classes/functions/endpoints, data schemas touched, and linked `FR-###` IDs.
2. **Tab 2 — `Data & Sequence Flow`**:
   - Step-by-step interactive flow selector (`Step 1` .. `Step N` + `Prev` / `Next` controls) covering the primary happy path and write/mutation paths.
   - Clicking a step highlights the active actor/component boxes and SVG connector path, and displays the exact request/event payload, schema validation, and persistence effect below.
3. **Tab 3 — `Resilience, Security & Constitution Gates`**:
   - Failure & recovery matrix (network timeouts, cold start, concurrency/CAS conflicts, partial failure, auth/RBAC denial, `--boost` adversarial vectors if run).
   - **Constitution Compliance & Constraints Summary**: Explicitly lists each `.specify/memory/constitution.md` principle (and any `--council` review resolution notes) with verified `PASS` / design-guard status.

---

## 4. QA Visual Audit Checklist (`@qa-guardian` / Coordinator Pre-Gate Check)

Before presenting Phase 5.5 artifacts at the Visual Approval Gate (or continuing under `--auto-approve`), verify every item:

- [ ] Both `specs/<NNN-short-name>/visuals/architecture.html` and (if `has_ui_changes == true`) `specs/<NNN-short-name>/visuals/mockups.html` exist, and UserFacing copies are written to `<Artifact Directory Path>`.
- [ ] Zero forbidden external CDN URLs appear (`<script src=...>` contains at most `tailwindcss.min.js`; no external Mermaid/Chart.js/font links).
- [ ] Zero `:root { ... }` CSS color declarations exist; semantic `--background`, `--card`, `--foreground`, `--primary`, `--border` tokens are used cleanly.
- [ ] `specs/<NNN-short-name>/plan.md` contains a `## Visual Artifacts` section referencing the HTML files.
- [ ] Every User Story (`US1..USN`) and critical `FR-###` in `spec.md` is represented in the architecture inspector and (if UI) in `mockups.html`.
- [ ] Every interactive mockup includes `Populated`, `Empty`, `Loading`, and `Error` states grounded in the repository's real UI conventions.
- [ ] Every new/modified file path shown in `architecture.html` matches `specs/<NNN-short-name>/plan.md` and `data-model.md`.
- [ ] Inline `<script>` syntax has zero unbalanced braces/quotes and zero broken event handlers (tabs, state pills, SVG node selection all work cleanly).
