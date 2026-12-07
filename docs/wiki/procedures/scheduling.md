---
type: procedure
title: Scheduling
description: Run the daily collections with systemd timers instead of cron, one service and timer per watch mode.
tags: [systemd, scheduling, operations]
sources:
  - id: s1
    resource: systemd/argos-collect.service
  - id: s2
    resource: systemd/argos-collect.timer
  - id: s3
    resource: systemd/argos-cyber-collect.timer
  - id: s4
    resource: docker-compose.yml
generated:
  by: argos maintainers
  at: 2026-12-06T22:40:00+01:00
status: draft
---

# Why systemd
A timer gives a dedicated journal per run and, with `Persistent=true`, replays a run missed while the host was off[^s2].

# Units
- `argos-collect.service` calls `POST http://127.0.0.1:1207/api/refresh?trigger=systemd` with `curl`; the trigger marks the run as automatic in Santé[^s1].
- `argos-collect.timer` runs it daily at 09:15; `argos-cyber-collect.timer` runs the cybersecurity one at 10:15 on `/api/cyber/refresh`. Times follow the host time zone (`timedatectl status`)[^s2][^s3].
- Each timer file is also mounted read-only into its API container, which shows the schedule in the Assistants view[^s4].

The service talks to the web port: adjust the URL if you publish another port.

# Install
From the deployed copy, after `docker compose up -d --build`:

```bash
sudo cp systemd/argos-collect.service systemd/argos-collect.timer \
        systemd/argos-cyber-collect.service systemd/argos-cyber-collect.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now argos-collect.timer argos-cyber-collect.timer
systemctl list-timers 'argos-*'
```

# Check
```bash
sudo systemctl start argos-collect.service              # one run now
journalctl -u argos-collect.service -n 50 --no-pager
curl --fail http://127.0.0.1:1207/api/refresh            # progress of the current run
curl --fail http://127.0.0.1:1207/api/rag/index/status
systemd-analyze calendar '*-*-* 09:15:00'
```

[^s1]: `ExecStart`.
[^s2]: `OnCalendar`, `Persistent`.
[^s3]: `OnCalendar`.
[^s4]: `volumes` of `api` and `api-cyber`.
