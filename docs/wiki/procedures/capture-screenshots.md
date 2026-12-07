---
type: procedure
title: Capture the screenshots
description: Replay scripts/capture.py on a simulated API with fictitious data to regenerate docs/screenshots/.
tags: [screenshots, playwright, chromium, documentation]
sources:
  - id: s1
    resource: scripts/capture.py
  - id: s2
    resource: scripts/capture-fixture.json
  - id: s3
    resource: web/src/ThemeSwitch.tsx
  - id: s4
    resource: examples/report_261206_0915.md
generated:
  by: argos maintainers
  at: 2026-12-06T22:40:00+01:00
status: draft
---

# When
After any visible change of the interface, so the README shows the current views.

# Setup (once)
```bash
python3 -m venv "$PLAYWRIGHT_VENV"            # any path outside the repository
"$PLAYWRIGHT_VENV/bin/pip" install playwright
"$PLAYWRIGHT_VENV/bin/playwright" install chromium
```

# Run
```bash
(cd web && npm ci)                            # once, for the build
"$PLAYWRIGHT_VENV/bin/python" scripts/capture.py
```

The script[^s1]:
1. builds the app without `VITE_HOME_URL`;
2. serves `web/dist/` and a simulated `/api/` on a free local port: answers come from `scripts/capture-fixture.json` (fictitious sources and signals on `example.org`)[^s2], the report from `examples/`[^s4], the YAML files from the published configs and their `.example`;
3. opens a fresh browser context per theme (stored under `argos-theme` before the app starts[^s3]), `fr-FR`, `Europe/Paris`, a frozen clock, and a stored assistant conversation;
4. clicks each navigation tab by its accessible name and writes `docs/screenshots/{view}-{theme}.png` for `home`, `watch`, `assistant`, `analysis`, `health`, `config` in `dark` and `light`.

The viewport grows to the document height before each shot instead of `full_page`, so fixed elements (theme switch, background grid) stay in place. A page error fails the run. No backend, network, model or real data is involved.

# Check
Look at every image: only fictitious data, no host, path or real name. Two runs give the same images up to anti-aliasing.

[^s1]: `api_payload`, `Handler`, `capture_theme`, `main`.
[^s2]: Whole file.
[^s3]: `KEY`.
[^s4]: Served by `/api/summary`.
