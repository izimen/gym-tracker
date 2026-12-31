<!-- generated-by: gsd-doc-writer -->
# Verifying a local Gym Tracker instance

## Distinguish archive mode from a storage failure

Start with the SQLite preview in the [README](../README.md). [app.py](../app.py) reads configuration on import and can create an admin record. Choose a disposable database before starting Python or collecting tests.

| Request | Expected result | If the result differs |
| --- | --- | --- |
| `GET /health` | HTTP 200 and `status: healthy` when the database read succeeds | HTTP 503 indicates degraded storage access. Check the SQLite directory or Firestore configuration. The legacy `firestore` field reports readiness for either backend. |
| `GET /api/occupancy` | With collection disabled, `status: archived` and `entries_today: null` | A numeric count of zero means something different from missing live data. Check `SCRAPER_ENABLED` in the server process. |
| `GET /api/workouts/month/2026/1` | With storage available and no session, HTTP 401. With a valid session, the current user's January workouts. | Check the session and the month parameter. [The handler](../routes/workouts.py) accepts years from 2020 through 2100 and months from 1 through 12. |

## Run regression tests

From the repository root, activate the virtual environment and use the same isolated database settings as the preview. Stop the preview server first.

```bash
python -m pip install -r requirements.txt pytest
python -m pytest tests/test_docstore.py tests/test_api.py -v
python -m pytest tests/ -v
```

[Document store tests](../tests/test_docstore.py) use temporary SQLite files. [API tests](../tests/test_api.py) cover edits from the dashboard and calendar, including the distinction between omitting a field and explicitly clearing it.

For the dashboard's weight input, run the separate [JavaScript regression test](../tests/dashboard.test.js) with a Node.js release that supports the built-in test runner.

```bash
node --test tests/dashboard.test.js
```
