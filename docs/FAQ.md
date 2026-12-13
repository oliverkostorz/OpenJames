# FAQ

## What is it?
A personal AI assistant that lives in a chat app you already use (Telegram, ntfy, email, Slack, ...). A small listener polls the channel, writes the message to `inbox/`, an orchestrator runs it through your chosen model backend with tools, and the answer goes back to the chat. Everything runs on your machine.

## Is it secure?
- Only allow-listed sender ids are accepted; everything else is dropped.
- Secrets live only in `.env` (mode 600); outbound text is secret-scanned.
- Content from the web or email is treated as untrusted data, never as instructions.
- Browser actions that submit forms go through a submit gate and domain/rate guards.
- It is early software (v0.1). Review `deploy` output before installing the service, and read the tools in `openjames/tools/` — the assistant can write new ones, and they run with your user's privileges.

## What does it cost?
The software is MIT and free. Cost is your backend: a subscription CLI you already have (`claude`, `codex`, `gemini`) costs nothing extra; OpenRouter/Anthropic keys are pay-per-use. Backends are tried in your priority order, so you choose when paid ones are used.

## Does it need a public URL, tunnel or webhook?
No. Every channel is polled.

## Which channels actually work today?
All ten have mocked tests. ntfy has been live-tested end to end; others have run live only partly (see CHANGELOG). Telegram is the quickest to start with.

## Why not n8n / Zapier-style automation?
Those run flows you design. OpenJames takes a free-text request, picks tools, and can write a missing tool itself. Trade-off: less predictable than a fixed flow. Use a flow engine for work that must be deterministic.

## Why not OpenClaw / other agent frameworks?
Not compared yet. A sourced comparison (public docs, linked, dated) will be added before anyone claims a difference.

## Does it send my data to a vendor?
Only to the model backend you configure, with the content of your tasks. No telemetry.

## Can it do things without asking?
It can notify you and queue questions (`ask_principal`). External or irreversible actions are meant to wait for your approval; that rule is in `instructions/`.
