"""Offline "demo" provider.

Lets you click around the whole app without an API key or a local model.
Embeddings are plain feature hashing over words (so retrieval is keyword-ish, not
semantic) and the "answer" is just the best matching sentences from the retrieved
chunks. Good enough to show the pipeline end to end, not meant for real use.
"""

import asyncio
import hashlib
import math
import re

from langchain_core.embeddings import Embeddings

_WORD = re.compile(r"[a-z0-9]+")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_HEADING = re.compile(r"^\s*#+\s.*$", re.MULTILINE)

STOPWORDS = set(
    "a an and are as at be but by can do does for from has have how i if in is it its "
    "of on or so that the their them there this to was what when where which who why "
    "will with you your".split()
)


def _words(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if len(w) > 1 and w not in STOPWORDS]


class HashingEmbeddings(Embeddings):
    def __init__(self, dims: int = 384):
        self.dims = dims

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dims
        for word in _words(text):
            h = int.from_bytes(hashlib.blake2b(word.encode(), digest_size=8).digest(), "little")
            vec[h % self.dims] += 1.0 if h >> 63 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def extractive_answer(question: str, hits: list) -> str:
    if not hits:
        return (
            "I couldn't find anything about that in the uploaded documents. "
            "Try uploading a file on the Documents page first."
        )

    q_words = set(_words(question))
    scored = []
    for hit in hits:
        # Drop markdown headings, otherwise they get glued onto the next sentence.
        body = _HEADING.sub("", hit.text).replace("\n", " ")
        for sentence in _SENTENCE.split(body):
            sentence = sentence.strip()
            if len(sentence) < 25:
                continue
            overlap = len(q_words & set(_words(sentence)))
            if overlap:
                scored.append((overlap, sentence, hit))

    scored.sort(key=lambda s: s[0], reverse=True)
    if not scored:
        best = hits[0]
        return f"The closest match was in **{best.filename}**, but nothing in it clearly answers the question."

    lines = ["Here's what the documents say:\n"]
    for _, sentence, hit in scored[:3]:
        where = hit.filename + (f", p. {hit.page}" if hit.page else "")
        lines.append(f"> {sentence}\n>\n> — *{where}*\n")
    lines.append("_Demo mode: switch to a real model in Settings to get written answers._")
    return "\n".join(lines)


async def stream_text(text: str, delay: float = 0.012):
    # Fake streaming so the demo feels the same as a real model in the UI.
    for token in re.split(r"(\s+)", text):
        if token:
            yield token
            await asyncio.sleep(delay)
