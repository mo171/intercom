"""The status of each upload, per file, in this process's memory: GET /jobs/{id} reads it."""

import threading

from app.api.schemas import FileResult, Job


def job_from(meta: dict, files: dict[int, dict], job_id: str) -> Job:
    """The stored fields → a Job, with its overall status worked out from its files."""
    results = [FileResult(**files[n]) for n in sorted(files)]
    states = {f.status for f in results}
    if states <= {"done", "failed"}:  # every file finished
        status = "failed" if states == {"failed"} else "done"
    elif states == {"queued"}:
        status = "queued"
    else:
        status = "running"
    return Job(id=job_id, status=status, files=results,
               chunks=sum(f.chunks or 0 for f in results if f.status == "done"))


class MemoryJobStore:
    def __init__(self):
        self._jobs: dict[str, tuple[dict, dict[int, dict]]] = {}
        self._lock = threading.Lock()

    def create(self, job_id: str, names: list[str], tenant: str) -> Job:
        meta = {"tenant": tenant}
        with self._lock:
            self._jobs[job_id] = (meta, {n: {"name": name} for n, name in enumerate(names)})
        return self.get(job_id)[0]

    def update(self, job_id: str, n: int, **fields) -> None:
        with self._lock:
            self._jobs[job_id][1][n].update(fields)

    def get(self, job_id: str) -> tuple[Job, str] | None:
        """(the job, its tenant), or None."""
        with self._lock:
            stored = self._jobs.get(job_id)
            if stored is None:
                return None
            meta, files = stored[0], {n: dict(f) for n, f in stored[1].items()}
        return job_from(meta, files, job_id), meta["tenant"]
