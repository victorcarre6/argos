---
type: procedure
title: Telegram bot
description: Configure the optional Telegram bot that sends the report summary after each collection and answers with report sections or RAG assistant replies on demand.
tags: [telegram, reports, rag, configuration]
sources:
  - id: s1
    resource: backend/system/telegram.py
  - id: s2
    resource: config/telegram.yaml.example
  - id: s3
    resource: docker-compose.yml
  - id: s4
    resource: .env.example
  - id: s5
    resource: backend/rag/agent.py
generated:
  by: argos maintainers
  at: 2026-12-17T10:41:00+01:00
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
| `/new` | forgets the conversation of this chat |
| any other text | an answer of the RAG assistant, with the sources it cites |
| unknown `/command`, other number, message without text | a hint to send `/help` |

Replies always refer to the latest report. Long sections are split under `max_message_chars`.

# Questions to the assistant
Free text goes to the same RAG graph as the Assistants view, on the corpus of the mode that owns the bot[^s1][^s5].

- **Memory**: one session per chat, separate from the web sessions. The model receives the last 3 exchanges plus the current question (7 messages, `ASSISTANT_MESSAGE_LIMIT`); the web view keeps `session_message_limit`. Retrieval uses the current question only. A restart loses the memory.
- **Sources**: only the retrieved articles whose number appears in the answer are listed, with title and URL. The model may cite an article only to say it is off topic; it is then listed too.
- **Format**: messages are sent without `parse_mode`, so bold and heading marks are removed from the answer.
- **Queue**: questions run one at a time on a worker thread, so report commands stay responsive during an inference. `/new` goes through the same queue. Questions waiting at a restart are lost.
- **Failure**: the chat receives a generic message; the cause is only in `telegram.log`.

A reply refused by Telegram is logged and skipped; the listener goes on with the next message.

# Delivery state
A report is sent once. A failed delivery keeps it pending, and the next run retries it; a disabled bot or an incomplete configuration skips delivery without failing the run[^s1]. The optional `config/sentences.yaml` adds a random closing sentence to the summary.

[^s1]: `handle_update`, `_answer_question`, `_assistant_reply`, `poll_updates`, `send_summary_if_pending`, `telegram_status`, `start_bot_listener`.
[^s2]: Whole file.
[^s3]: `TELEGRAM_BOT_TOKEN` of `api` and `api-cyber`.
[^s4]: Bot tokens.
[^s5]: `answer` and its `message_limit`.
