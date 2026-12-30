# Alpha
First prototype integrated the Backend - Agent - Frontend

## Layout

- `backend/` is the backend and agent. See its README to run it.
- `frontend/` is the web UI. Its README has the step by step setup for running backend and frontend together on any laptop.

What the system supports and what we didn't test is in [supported inputs and known limits](backend/docs/sprint7/supported-inputs-and-limits.md).

## Run it with Docker

You need Docker with Compose. From the root of the repo:

```bash
docker compose up --build
```

Open http://localhost:8080. It starts without any key: the report comes from the rules, Gemini's second opinion shows an error and the chat can't answer.

- **Gemini:** create a `.env` file next to `docker-compose.yml` with `LLM_PROVIDER=gemini` and `GEMINI_API_KEY=your key`. Git ignores that file and the key never goes into the images.
- **English reports by default:** add `REPORT_LANGUAGE=en` to the same file.
- **Another port:** add `SOC_PORT=9000`.
- **Stop it:** `docker compose down`. Cases live in the `soc-data` volume, so they are still there next time. `docker compose down -v` deletes them.

The API has no authentication, so the app only listens on your own machine. It runs one backend worker on purpose. The `containers` workflow builds everything from scratch on every PR, runs the browser tests against it and checks that cases survive replacing the containers.

To develop, use the READMEs of each folder instead.

## Sprint 5: automatic investigation and conversation

Backend setup, new endpoints, automated tests and the opt-in live Gemini check are documented in [the implementation guide](backend/docs/SPRINT5_AUTOMATIC_INVESTIGATION_CHAT.md).
