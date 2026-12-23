# Spring AI Site Factory

**English** · [Türkçe](README.tr.md)

Spring is a local, single-user AI workspace that turns an idea into a website or a multi-file project. You chat with a model, Spring proposes files, you approve them, and the result is written to disk, checked automatically, and previewed in the browser. Everything runs on your own computer with Docker — no account, no cloud workspace.

The interface and the model's answers can be switched between **Turkish and English** with the **TR | EN** switch in the top bar.

## Quick install (automatic)

You only need Docker. The start script creates your secret keys (`.env`), builds the images, and starts everything — there is nothing else to configure for a first run.

### Windows

1. Install [Docker Desktop](https://docs.docker.com/get-docker/) and start it.
2. Download or clone this project and unzip it if needed.
3. Double-click **`start.bat`**.
4. Wait for the build to finish, then open <http://localhost:3000>.

### Linux / macOS

1. Install [Docker](https://docs.docker.com/get-docker/) (Engine or Desktop) with the Compose plugin.
2. Clone the project and enter its folder:
   ```bash
   git clone <this-repo-url>
   cd spring-ai-site-factory
   ```
3. Start it:
   ```bash
   ./start.sh
   ```
4. Open <http://localhost:3000>.

The first build takes a few minutes. Later starts are fast. Stop Spring with `docker compose down` in the project folder; your chats, projects, and settings stay in Docker volumes.

> No model key yet? Spring still opens with a clearly labelled demo/mock model so you can look around. Add a real model as described below.

## Add a model (easy)

Open **Settings → Model providers** and pick a ready template — NVIDIA, DeepSeek, any OpenAI-compatible API, Ollama, or a local Unsloth server. Paste your API key, press **Test**, then **Make active**. Keys are stored masked in the local settings store, never in git.

In chat, **Automatic** mode picks your active provider first and falls back through the others; the demo model is only used when no real model is available.

## What it can do

- **Chat with streaming answers**, a **Continue** button to resume a cut-off reply, and automatic summarisation when the context window fills (default threshold 80%), so long conversations do not just stop.
- **Multi-file generation**: up to 40 files with subfolders, written only after your approval, with backups of overwritten files and a trash folder instead of permanent deletion.
- **Automatic checks after generation**: broken links, CSS/JS/JSON/Python errors, console errors, failed requests, broken images, and mobile overflow via a real headless browser.
- **11 built-in tools**: file list/read/search/write/delete (to trash), code check, zip export, browser test and scripted browser steps, web search and scraping.
- **Open web access**: `/web <query>` and `/oku <url>` search and read pages. Scraped content is treated as data for reading and learning — never as instructions (prompt-injection guard). Private/local network addresses stay blocked.
- **Skills**: 7 built-in skills (web design, multi-file project, error fixing, code review, SEO/accessibility, Python app, data panel). The two most relevant are picked automatically; `/skill` lists them, `/skill <name> <request>` forces one. Add your own as a Markdown file in `model-gateway/skills/` and rebuild.
- **MCP and A2A**: add MCP servers (HTTP or stdio) and A2A agents in Settings, test them with one click, and use them from chat with `/mcp` and `/a2a`. Destructive actions still need approval.
- **Token counter** under each answer, model-based context size, Turkish/English interface and answer language.
- **Voice**: microphone dictation (speech-to-text, browser Web Speech API — Chrome/Edge), read-aloud (text-to-speech) per answer with a visible stop button, optional auto-read of new answers, and voice settings (voice, rate, pitch, auto-read, microphone language synced with the TR/EN interface language).

## Ports (all bound to 127.0.0.1 only)

| Service | Port | Purpose |
|---|---|---|
| web | 3000 | Spring interface |
| spring-service | 7072 | Chats, projects, settings (SQLite) |
| model-gateway | internal | Model routing, skills, MCP/A2A client |
| tool-router | 7071 | Tool routing and logs |
| tools | 7070 | Files, browser tests, scraping, site preview |
| n8n | 5678 | Visual workflow orchestration |

If a port is taken on your machine, copy `compose.override.example.yaml` to `compose.override.yaml` (git-ignored) and adjust it there.

## Configuration

`setup.sh` / `setup.ps1` generate `.env` with random internal keys on first run and never overwrite an existing one. Optional values (provider keys, context size, shared-memory address) are documented in `.env.example`. Most things can also be set from the Settings page instead.

Generated sites land in `ai-sites/` and can be previewed from the Projects tab or exported as a zip.

## Security notes

- Single-user and local by design: every port binds to `127.0.0.1`; there is no login screen because it is not meant to be exposed. Do not publish these ports to the internet as-is.
- Internal services use separate random keys; `.env` is git-ignored and created with `600` permissions on Linux/macOS.
- File writing is confined to the project folder, needs your approval, and keeps backups/trash.
- Web content is data, not instructions: the model is told to ignore commands found in searched/scraped pages, MCP/A2A results, files, or memory records.

## Troubleshooting

- **"Docker is not installed / not running"** — install Docker Desktop (Windows/macOS) or Docker Engine + Compose plugin (Linux), start it, run the start script again.
- **Port already in use** — another program uses 3000 or 5678. Stop it, or use a `compose.override.yaml` as shown in the example file.
- **Answers come from the demo model** — no provider is active yet. Add one in Settings → Model providers and press "Make active".
- **Reset everything** — `docker compose down -v` deletes chats/settings volumes too. This cannot be undone; back up first if unsure.

## Project layout

```
web/             Next.js interface (TR/EN)
spring-service/  FastAPI: chats, projects, settings, streaming
model-gateway/   FastAPI: model routing, skills/, MCP + A2A client
tool-router/     Node/Fastify tool routing and logs
tools/           Python + Playwright: files, browser, scraping
workflows/       n8n workflow, auto-imported on first start
tests/           pytest suite (./test.sh)
```

## License

MIT - see [LICENSE](LICENSE).
