# Wiki log

## 2026-12-06
- **Creation** [Watch modes](/concepts/watch-modes.md)
- **Creation** [Collection pipeline](/components/collection-pipeline.md)
- **Creation** [RAG and reports](/components/rag-and-reports.md)
- **Creation** [Tests and non-regression](/procedures/tests-and-non-regression.md), adapted from earlier internal notes
- **Creation** [Capture the screenshots](/procedures/capture-screenshots.md)
- **Creation** [Scheduling](/procedures/scheduling.md), [Telegram bot](/procedures/telegram-bot.md) and [Log shipping](/procedures/log-shipping.md), generic versions of earlier deployment notes

## 2026-12-12

- **Update** [Collection pipeline](/components/collection-pipeline.md): `POST /api/collection/resolve` replays the AI outputs without fetching

## 2026-12-17

- **Update** [Telegram bot](/procedures/telegram-bot.md): free text is answered by the RAG assistant, `/new` resets the chat memory, a refused reply no longer stops the listener
- **Update** [RAG and reports](/components/rag-and-reports.md): per-caller `message_limit`
