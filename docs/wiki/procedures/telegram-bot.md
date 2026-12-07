---
type: procedure
title: Telegram bot
description: Configure the optional Telegram bot that sends the report summary after each collection and answers with report sections on demand.
tags: [telegram, reports, configuration]
sources:
  - id: s1
    resource: backend/system/telegram.py
  - id: s2
    resource: config/telegram.yaml.example
  - id: s3
    resource: docker-compose.yml
  - id: s4
    resource: .env.example
generated:
  by: argos maintainers
  at: 2026-12-06T22:40:00+01:00
status: draft
---

# What it does
Telegram is the last step of a collection run: once a new report exists, the bot sends its summary (titles and short descriptions of the themes) to every allowed chat, then waits for replies. Each mode has its own bot, configuration and delivery state[^s1][^s3].

# Setup
1. Create a bot with BotFather and keep its token.
2. Each recipient sends `/start` to the bot; read their `message.chat.id` with the Bot API `getUpdates` **before** starting Argos. Once Argos runs, it is the only consumer of the updates (long polling).
3. Put the token in `.env` only, never in YAML: `TELEGRAM_BOT_TOKEN` for the AI mode, `CYBER_TELEGRAM_BOT_TOKEN` for the cybersecurity one. Compose passes the second one as `TELEGRAM_BOT_TOKEN` inside `api-cyber`[^s3][^s4].
4. In `config/telegram.yaml` (or `config/cyber/telegram.yaml`), copied from the `.example`[^s2]:

```yaml
enabled: true
bot_token_env: "TELEGRAM_BOT_TOKEN"
chat_ids:
  alice: "<chat id>"
max_message_chars: 3900
```

5. Rebuild the API service of that mode. The bot card in the Assistants view shows whether the token and the chats are configured.

# Commands
Only chats listed in `chat_ids` get an answer[^s1].

| Message | Answer |
|---|---|
| `/start`, `/help` | usage |
| `/download` | the full Markdown report as a document |
| `1` to `4` | the section with that number, if the latest report has it |
| `5` | the `Autre` section |
| anything else | a hint to send `/help` |

Replies always refer to the latest report. Long sections are split under `max_message_chars`.

# Delivery state
A report is sent once. A failed delivery keeps it pending, and the next run retries it; a disabled bot or an incomplete configuration skips delivery without failing the run[^s1]. The optional `config/sentences.yaml` adds a random closing sentence to the summary.

[^s1]: `handle_update`, `send_summary_if_pending`, `telegram_status`, `start_bot_listener`.
[^s2]: Whole file.
[^s3]: `TELEGRAM_BOT_TOKEN` of `api` and `api-cyber`.
[^s4]: Bot tokens.
