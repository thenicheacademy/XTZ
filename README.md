# XTZ

XTZ is a self-hostable website chatbot. Add your own content, then embed a chat widget that answers visitor questions from that content and cites its sources.

It is an open-source alternative to Chatbase. XTZ is not affiliated with Chatbase.

![Owner dashboard](docs/screenshots/dashboard.png)

![Chat widget on a sample site](docs/screenshots/widget.png)

## Why XTZ

- One command to start, then a working widget in minutes
- Single-owner dashboard protected by a token generated on first run
- Knowledge from pasted text, PDF/TXT/Markdown uploads, or pages on a site you control
- Bring your own model: any OpenAI-compatible API, or local Ollama
- Answers stay grounded in your content, with citations, and say “I don’t know” when the content does not cover the question
- One-line script embed, conversation log, Docker, and persistent storage
- Demo mode with sample content works without an API key

## Quick start

Clone the repository:

```bash
git clone https://github.com/thenicheacademy/XTZ.git
cd XTZ
```

### Docker

```bash
docker compose up --build
```

Open [http://localhost:8080](http://localhost:8080). The admin token is printed in the container logs on first start:

```bash
docker compose logs xtz
```

Data is stored in the `xtz-data` volume.

### Python

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install .
xtz
```

The token is printed in the terminal and written to `data/admin-token.txt`. There is no default password.

## Add the widget

1. Sign in with the admin token.
2. Keep the demo sources, or add your own knowledge.
3. Copy the embed snippet from the dashboard and paste it before `</body>`:

```html
<script src="https://chat.example.com/widget.js" data-bot="YOUR_BOT_ID" async></script>
```

4. Set the widget name, colour, greeting, and allowed domains.
5. Connect a model when you want generated answers. Until then, demo mode quotes the matching passages.

API keys stay on the server. They are never sent to the browser.

## Knowledge import rules

URL and sitemap import is for a site you control:

- Only the host you enter is fetched
- Private, loopback, and link-local addresses are blocked
- `robots.txt` is respected
- A page cap limits how many pages are imported

## Model setup

In the dashboard, choose **OpenAI-compatible API** or **Ollama**.

| Provider | Typical base URL | Notes |
| --- | --- | --- |
| OpenAI-compatible | `https://api.openai.com/v1` | Any compatible gateway works if it speaks `/chat/completions` |
| Ollama | `http://127.0.0.1:11434` | From Docker, use the host address your runtime provides |

An embedding model is optional. Without one, XTZ uses keyword retrieval.

## Configuration

Copy [`.env.example`](.env.example) if you need to change the data directory, port, crawl cap, or rate limit.

## Development

```bash
pip install -e ".[dev]"
pytest
```

## Want it hosted for you?

[https://aifusionx.space/](https://aifusionx.space/)

## Licence

Apache-2.0. Copyright XTZ contributors.

Branding lives in [`xtz/brand.py`](xtz/brand.py) so the project can be renamed in one place.
