# Database

Kestrel uses PostgreSQL. The tables are defined in `backend/app/models.py`.

| Table | What is in it |
|---|---|
| `ai_config` | The current AI settings. It always has one row. |
| `provider_credentials` | Encrypted API keys and server addresses, one row per provider. |
| `documents` | One row per uploaded file, with its status and number of chunks. |
| `query_logs` | One row per question, with the answer, time, tokens, sources and rating. |

The text chunks are not here. They are in Chroma.

## Migrations

A migration is a small script that changes the tables without losing the data in them. I use Alembic for this. The scripts are in `backend/migrations/versions`.

You don't need to run anything by hand. The backend runs any new migrations when it starts.

The first version of the app created its tables without Alembic. If you have a database from that time, the backend notices it, marks it as version `0001` and continues. Your data stays.

## Changing a table

1. Start Postgres and set up the backend as described in [Developing without Docker](../README.md#developing-without-docker).
2. Start the backend once, so your database is up to date.
3. Edit `backend/app/models.py`.
4. Create the migration from the `backend` folder. Use the next free number:

   ```bash
   alembic revision --autogenerate --rev-id 0002 -m "add something"
   ```

5. Open the new file and read it. Alembic can get things wrong. For example, it sees a renamed column as one column deleted and another one added, which would lose the data.
6. Restart the backend to apply it.

To undo the last migration:

```bash
alembic downgrade -1
```

The backend will apply it again the next time it starts, so fix or delete the migration file before that.

Be careful with this on real data. Undoing a migration that added a column also deletes what was in that column.

If you change a model and forget the migration, one of the tests fails.
