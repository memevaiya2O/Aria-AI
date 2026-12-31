# Aria

A clean, minimal **FastAPI wrapper for the Gemini Web API** — a chat API with a romantic AI companion persona, built for simplicity.

## Features

- 🪶 Clean, minimal FastAPI code with no demo mode and no external config files
- 💌 AI girlfriend persona with a full English system prompt
- 🔁 Persistent conversation sessions (reuse `session_id` for context)
- ⚡ Server-Sent Events streaming with word-by-word deltas
- 📦 Ready for Vercel or any Python ASGI host

## Setup

1. **Paste your credentials** — open `index.py` and replace the two placeholder values:

   ```python
   SECURE_1PSID = "<PASTE_YOUR_SECURE_1PSID_COOKIE_HERE>"
   SECURE_1PSIDTS = "<PASTE_YOUR_SECURE_1PSIDTS_COOKIE_HERE>"
   ```

2. **Install dependencies**:

   ```bash
   pip install -r requirements.txt
   ```

3. **Run locally**:

   ```bash
   uvicorn index:app --host 0.0.0.0 --port 8000
   ```

## API

### Health

```bash
curl http://localhost:8000/
```

```json
{"status": "alive", "service": "Aria", "version": "1.0.0"}
```

### Chat (standard)

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"text": "Hello, who are you?"}'
```

```json
{
  "status": "success",
  "session_id": "default",
  "reply": "Hi darling, I'm Aria..."
}
```

**Body parameters:**

| Field | Type | Description |
|-------|------|-------------|
| `text` | string | Your message (required, max 10,000 chars) |
| `session_id` | string | Reuse a session to keep conversation context |
| `new_session` | boolean | Start a fresh conversation session |

### Chat (streaming)

```bash
curl -N -X POST http://localhost:8000/api/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"text": "Tell me something sweet"}'
```

Streams `data:` SSE events with `delta` chunks, ending with a `done` event.

## Deploy to Vercel

The repo includes a `vercel.json`. Connect the repository on Vercel, add your cookie values to the project's environment settings, and deploy.

## Notes

- Session state is held in memory; restarting resets conversations.
- Never commit real session cookies to source control.

## Created by

<div align="center">

**Tribhuj Bhai**

[![Telegram](https://img.shields.io/badge/Telegram-t.me%2FTribhujBhai-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/TribhujBhai)

<br>

**©️ TechMethod**

[![Telegram](https://img.shields.io/badge/Telegram-t.me%2FTechMethod-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/TechMethod)

</div>
