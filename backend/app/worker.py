"""Run the analysis worker on its own: python -m app.worker (set STOREY_INLINE_WORKER=0 on the API)."""
import logging

from .db import init_db
from .pipeline import Worker

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    init_db()
    w = Worker()
    w.start()
    w.join()
