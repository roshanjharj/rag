# Testing and CI

## Running the tests

You only need Docker:

```bash
docker compose -f docker-compose.test.yml run --rm --build tests
```

It starts a separate, empty Postgres and runs the backend tests on it. Your own data is not touched.

To remove the test containers afterwards:

```bash
docker compose -f docker-compose.test.yml down
```

You can also run `pytest` directly from the `backend` folder. Install `requirements-dev.txt` and set `TEST_DATABASE_URL` to an empty database. Its name must end in `_test`, because the tests delete everything in it.

## What is real and what is fake

- **Postgres is real.** The monitoring page uses Postgres features that SQLite doesn't have, so testing on SQLite would not prove much.
- **Chroma is real**, but it runs in memory.
- **The AI model is fake.** It always gives the same answer. The tests are free, fast and give the same result every time.

So the tests check that the right text is sent to the model and that the reply is handled properly. They don't check how good a real model's answers are.

## What is tested

| File | What it checks |
|---|---|
| `test_documents.py` | Upload, reading PDF and DOCX, delete, re-index |
| `test_chat.py` | Answers, sources, errors, stopping early, ratings |
| `test_settings.py` | Validation, encrypted keys, choosing the right provider |
| `test_monitoring.py` | The numbers on the Monitoring page |
| `test_migrations.py` | Migrations match the models and can be undone |
| `test_health.py` | The health check, also when the database is down |

There are no frontend tests yet. CI only checks that the frontend passes linting and builds.

## Bugs that now have a test

1. **Documents stuck on processing.** If you uploaded a good file and a bad file together, the request failed, but the good file was already saved and never got indexed. Now all files are checked first, and nothing is saved unless all of them are fine.
2. **Health check crashing.** When Postgres was down, the health check returned an error page instead of saying the database was down.
3. **Finished answers logged as cancelled.** If the browser closed the connection right after the last word, a complete answer could be saved as cancelled. That made the monitoring numbers wrong.

## CI

GitHub Actions runs on every pull request and every push to `main`. The file is `.github/workflows/ci.yml`. It has three jobs:

1. **backend** checks the code style with Ruff and runs the tests. It fails if less than 90% of the code is covered.
2. **frontend** runs the linter and builds the site.
3. **docker** builds the real images, starts everything and checks that the app answers. It runs only if the first two pass.
