---
type: procedure
title: Log shipping
description: Keep the logs on the local disk and copy them to a mounted network share with a user timer, without losing lines when the share is away.
tags: [logging, systemd, operations]
sources:
  - id: s1
    resource: backend/system/logs.py
  - id: s2
    resource: systemd/ship-logs.py
  - id: s3
    resource: systemd/argos-ship-logs.service
  - id: s4
    resource: systemd/argos-ship-logs.timer
  - id: s5
    resource: docker-compose.yml
  - id: s6
    resource: tests/tdd/test_logging.py
generated:
  by: argos maintainers
  at: 2026-12-06T22:40:00+01:00
status: draft
---

# Local logs
Each API writes `api.log`, `collect.log` and `telegram.log`, timestamped in ISO 8601 with the level, to `/var/log/app`, which Compose maps to `data/logs/` (AI) and `data-cyber/logs/` (cybersecurity). Each stream rotates at 5 MiB with three archives[^s1][^s5].

# Copy to a share (optional)
`systemd/ship-logs.py` copies complete lines to `<share>/argos/<host>/{ia,cyber}-{api,collect,telegram}.log`[^s2]:
- the share root is `ARGOS_LOG_SHARE` (default `/srv/logs`), or `--destination`;
- it refuses a destination that is not on a network mount, so an unmounted share never fills the local disk;
- it saves its offsets in `data/.log-shipper.json` only after the batch is written; a stop between the two can replay the last batch;
- when the share comes back, it catches up from the active files and the local archives still present; an outage longer than the local retention loses the rotated-out segments.

# Install (user timer, every 15 s)
The unit expects the deployed copy at `~/argos`; adjust `ExecStart` otherwise. Set the share with `Environment=ARGOS_LOG_SHARE=...` in a drop-in (`systemctl --user edit argos-ship-logs.service`)[^s3][^s4].

```bash
mkdir -p ~/.config/systemd/user
install -m 0644 -t ~/.config/systemd/user systemd/argos-ship-logs.service systemd/argos-ship-logs.timer
systemctl --user daemon-reload
systemctl --user enable --now argos-ship-logs.timer
journalctl --user -u argos-ship-logs.service -n 25
```

# Test locally
`python systemd/ship-logs.py --local-test --destination <tmp dir> --state <tmp file>` skips the mount check for a temporary destination; `tests/tdd/test_logging.py` covers the catch-up after an outage and a local rotation, the unmounted-share guard and the copy of complete lines only[^s2][^s6].

[^s1]: Stream names, rotation.
[^s2]: `network_mount`, `sync_stream`, `ship`, `main`.
[^s3]: `Environment`, `ExecStart`.
[^s4]: `OnCalendar`.
[^s5]: `volumes` `/var/log/app`.
[^s6]: Whole module.
