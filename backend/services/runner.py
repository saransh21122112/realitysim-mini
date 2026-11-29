"""Background execution: one dispatcher thread, a process pool for batches, live state in memory."""
import copy
import logging
import multiprocessing
import os
import queue
import threading
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

from sqlalchemy import select

from simulation_engine.adaptive_controller import run_experiment

from ..models.db import Experiment, utcnow

log = logging.getLogger("realitysim")
ACTIVE = ("queued", "running")


class Runner:
    # shortcut: single in-process queue; move to a real job queue when running more than one API process.
    def __init__(self, sessions, workers: int | None = None):
        self.sessions = sessions
        self.workers = workers or int(os.environ.get("SIM_WORKERS", 0)) or max(1, (os.cpu_count() or 2) - 1)
        self.pool = self._new_pool()
        self.live: dict[str, dict] = {}
        self.cancels: dict[str, threading.Event] = {}
        self.jobs: queue.Queue = queue.Queue()
        self.lock = threading.Lock()
        self._mark_interrupted()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def _new_pool(self):
        # lower priority: the browser and this server stay responsive while every core is simulating
        return ProcessPoolExecutor(self.workers, mp_context=multiprocessing.get_context("spawn"),
                                   initializer=getattr(os, "nice", None), initargs=(10,) if hasattr(os, "nice") else ())

    def _mark_interrupted(self):
        with self.sessions.begin() as s:
            for e in s.scalars(select(Experiment).where(Experiment.status.in_(ACTIVE))):
                e.status, e.error, e.finished_at = "interrupted", "Server stopped before completion.", utcnow()

    def submit(self, experiment_id: str, config: dict):
        with self.lock:
            self.cancels[experiment_id] = threading.Event()
            self.live[experiment_id] = {"version": 0, "status": "queued", "phase": "queued", "progress": None,
                                        "decisions": [], "interim": [], "strategies": None, "params": None,
                                        "workers": self.workers}
        self.jobs.put((experiment_id, config))

    def cancel(self, experiment_id: str) -> bool:
        event = self.cancels.get(experiment_id)
        if event:
            event.set()
        return event is not None

    def snapshot(self, experiment_id: str) -> dict | None:
        with self.lock:
            state = self.live.get(experiment_id)
            return copy.deepcopy(state) if state else None

    def _update(self, experiment_id, event=None, **changes):
        with self.lock:
            state = self.live[experiment_id]
            if event:
                kind = event["type"]
                if kind == "decision":
                    state["decisions"].append(event["decision"])
                elif kind == "progress":
                    state["progress"] = event
                elif kind == "interim":
                    state["interim"].append(event)
                elif kind == "phase":
                    state.update({k: v for k, v in event.items() if k != "type"})
            state.update(changes)
            state["version"] += 1

    def _loop(self):
        while True:
            item = self.jobs.get()
            if item is None:
                return
            experiment_id, config = item
            try:
                self._execute(experiment_id, config)
            except Exception:  # keep the dispatcher alive whatever happens to one job
                log.exception("dispatcher failure for %s", experiment_id)

    def _execute(self, experiment_id, config):
        cancel = self.cancels[experiment_id]
        results, error = None, None
        if cancel.is_set():
            status = "cancelled"
        else:
            self._save(experiment_id, status="running")
            self._update(experiment_id, status="running")
            try:
                results = run_experiment(config, self.pool, lambda e: self._update(experiment_id, e),
                                         cancel.is_set, parallelism=self.workers)
                status = results["status"]
            except Exception as exc:
                log.exception("experiment %s failed", experiment_id)
                status, error = "failed", f"{type(exc).__name__}: {exc}"
                if isinstance(exc, BrokenProcessPool):
                    self.pool = self._new_pool()
        changes = {"status": status, "results": results, "error": error, "finished_at": utcnow()}
        if results:
            changes["total_runs"] = results["runs_per_strategy"] * len(results["strategies"])
            changes["elapsed_s"] = results["elapsed_s"]
        self._save(experiment_id, **changes)
        self._update(experiment_id, status=status, phase="finished", error=error)
        self.cancels.pop(experiment_id, None)

    def _save(self, experiment_id, **changes):
        with self.sessions.begin() as s:
            row = s.get(Experiment, experiment_id)
            for k, v in changes.items():
                setattr(row, k, v)

    def shutdown(self):
        for event in list(self.cancels.values()):
            event.set()
        self.jobs.put(None)
        self.thread.join(timeout=10)
        self.pool.shutdown(wait=False, cancel_futures=True)
