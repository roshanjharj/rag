# How Kestrel works

This page explains what happens inside the app, step by step. You don't need to know LangChain to follow it.

## The parts

There are four containers:

| Container | What it does |
|---|---|
| frontend | The React website, served by nginx. It also passes `/api` calls to the backend. |
| backend | The FastAPI app. All the logic is here. |
| postgres | Stores settings, the list of documents and a log of every question. |
| chroma | Stores the document chunks and their vectors, used for searching. |

Uploaded files are kept in a Docker volume called `uploads`.

## When you upload a file

1. The backend checks the file type and size. It accepts PDF, DOCX, Markdown and text files, up to 25 MB each.
2. If one file in the upload is not allowed, the whole upload is rejected. Nothing is half saved.
3. The file is saved and shows as **processing**. The rest happens in the background, so you don't have to wait.
4. The text is taken out and cut into small pieces, called chunks. By default a chunk is up to 1000 characters, and up to 150 characters are repeated between neighbouring chunks so a sentence at the edge doesn't lose its meaning.
5. Each chunk is turned into a list of numbers, called an embedding. Texts with a similar meaning get similar numbers.
6. The chunks go into Chroma and the document changes to **ready**. If something goes wrong it changes to **failed**. Hover over the label to see the reason.

## When you ask a question

1. The question is turned into an embedding too.
2. Chroma returns the 4 chunks closest to it. You can change this number in AI settings.
3. The backend sends the model the system prompt, those chunks, the last 10 chat messages and the question.
4. The answer comes back word by word, so you see it while it is being written.
5. The question, answer, sources, time taken and token count are saved in the `query_logs` table.

If the model fails or you press stop, that is saved as well, along with the part of the answer that had already arrived.

## Why each embedding model has its own collection

Numbers from two different embedding models can't be compared. It would be like comparing kilometres with kilograms. So each model gets its own collection in Chroma.

This means that after changing the embedding model, the old documents won't be found until you click **Re-index all** on the Documents page. The app shows a warning when this is needed.

If you only change the chunk size or overlap, there is no warning. Old documents keep their old chunks until you re-index them.

## API keys

Keys typed into the settings page are encrypted before they are saved in Postgres. The key used for encryption comes from `SECRET_KEY` in `.env`. The browser only ever gets a masked version, like `sk-••••1234`.

If you change `SECRET_KEY`, the saved keys can't be read any more and you have to enter them again.

## Demo mode

The app starts in demo mode, which needs no API key. It matches words instead of meaning, and it shows sentences from your documents instead of writing an answer. It is there to try the app, not for real use.

## Monitoring

Everything on the Monitoring page comes from the `query_logs` table:

- **Error rate** is the share of questions that failed.
- **p95 latency** means 95% of the questions were answered faster than this. It shows the slow cases that an average hides.
- **Helpful** is the share of thumbs up among all rated answers.
