"""Work that takes longer than a page should wait, run in a background thread.

The page that starts it gets a job number at once, and the job's page reloads
itself every few seconds to show how far it is. Jobs live in memory: they are
lost when the server stops, which is fine for one person on their own computer.
"""

import threading
import uuid
from dataclasses import dataclass, field
from typing import Optional

KEEP = 5  # finished jobs kept for their pages


@dataclass
class Job:
    total: int
    done: int = 0
    result: object = None
    error: Optional[str] = None
    finished: bool = False
    thread: Optional[threading.Thread] = field(default=None, repr=False)

    def step(self) -> None:
        self.done += 1


JOBS: dict[str, Job] = {}


def start(work, total: int) -> str:
    """Run work(job) in a thread; its return value becomes job.result."""
    job = Job(total)

    def run():
        try:
            job.result = work(job)
        except ValueError as error:  # planning explains itself in a sentence
            job.error = str(error)
        finally:
            job.finished = True

    for old in [key for key, other in JOBS.items() if other.finished][:-KEEP]:
        del JOBS[old]
    key = uuid.uuid4().hex
    JOBS[key] = job
    job.thread = threading.Thread(target=run, daemon=True)
    job.thread.start()
    return key
