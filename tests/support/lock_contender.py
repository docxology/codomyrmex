"""Importable spawn target for the LocalLock contention regression."""

from codomyrmex.concurrency.locks.distributed_lock import LocalLock


def try_process_lock(name: str, lock_dir: str) -> bool:
    """Try once in the child and release any acquired lock before replying."""
    contender = LocalLock(name, lock_dir=lock_dir)
    acquired = contender.acquire(timeout=0)
    if acquired:
        contender.release()
    return acquired
