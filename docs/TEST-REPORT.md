# Build & validation report — 2026-11-07

## Verified in the artifact-generation environment

- [PASS] `pytest -q tests/test_backend.py` — **4/4** tests: Spring CRUD + search + deterministic SSE + soft delete; filesystem project scope + symlink/traversal protection + handler discovery + preview; mock site generator + JSON validation; workflow and DTCG token JSON.
- [PASS] `python -m compileall -q spring-service model-gateway tools` — Python syntax compilation.
- [PASS] `node --check tool-router/server.js` and `node --check tool-router/test/router.test.js` — JavaScript source syntax.
- [PASS] YAML parsed by PyYAML (six services), JSON parsed by Node (workflow + tokens).
- [PASS] Token CSS generated using `node tokens/build.mjs`.

## Not verified here (important)

- [NOT RUN] `docker compose up --build -d`: **Docker executable is not installed** in the current artifact-generation sandbox. Full cross-container integration and n8n publish-on-start cannot be asserted.
- [NOT RUN] `cd tool-router && npm test`: npm registry access returns **EAI_AGAIN**, so Fastify/Ajv dependencies could not be installed here. Ten Node tests are included, but 10/10 is **not claimed**.
- [NOT RUN] Next.js production build, visual browser screenshots, Playwright UI automation, Lighthouse, DeepSeek live API, Unsloth inference, real streaming first-token SLO and P95 benchmarks.

## Target-machine acceptance checklist

1. Run `./start.sh` or `start.bat` on a computer with Docker Desktop, then check `docker compose ps`.
2. Check `docker compose logs n8n` for import/publish success; verify `http://localhost:5678/webhook/spring-message` is registered. Do not send production data to n8n editor before setting up its owner account.
3. Open `http://localhost:3000`. Create a project and send a website prompt **with writing approval**. Check tool cards and `ai-sites/<slug>/index.html`.
4. Inspect preview and run the browser test button. Check `/api/router/tools/log` through the UI.
5. Test a chat, refresh the page, search, rename/pin/archive, export via Spring API and abort before completion.
6. Connect actual models and benchmark cloud/local ratios and response performance before claiming PRD success targets.

## Scope & security limitations

This is a useful, reasonably complete local development MVP. It is **not** a verified production deployment; not multiuser; not protected by a frontend login; no full token-by-token n8n streaming; not a Java Spring Boot implementation; and no automatic GPU/Unsloth installation. Treat all model-generated source as untrusted and inspect before deployment.
- [PASS] JSX source files parsed with the available TypeScript JSX parser (no syntax diagnostics). This checks syntax, **not** a Next.js build.
