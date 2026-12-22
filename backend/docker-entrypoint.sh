#!/bin/sh
# Prepare the database, then start the API (or the command given).
set -e

echo "Applying database migrations…"
alembic upgrade head

# The question bank needs Ollama for its embeddings. Seeding is idempotent: only
# missing questions are embedded. If Ollama isn't reachable yet, the API still
# starts (everything but RAG works) and the next start seeds the bank.
if [ "${SEED_QUESTION_BANK:-true}" = "true" ]; then
  echo "Seeding the question bank…"
  python -m dojo.modules.question_bank.seed \
    || echo "WARNING: question bank not seeded (is Ollama running with ${OLLAMA_EMBEDDING_MODEL:-nomic-embed-text}?)."
fi

exec "$@"
