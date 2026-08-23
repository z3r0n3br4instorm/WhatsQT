"""
Thread management utilities for WhatsQT.
Guarantees running QThread instances are never garbage collected while active.
"""

from PyQt6.QtCore import QThread

_ACTIVE_THREADS = set()

def safe_start_thread(thread: QThread) -> QThread:
    """
    Safely keeps a persistent reference to a QThread until it finishes execution,
    preventing 'QThread: Destroyed while thread is still running' aborts.
    """
    if thread is None:
        return None
    _ACTIVE_THREADS.add(thread)
    def _cleanup():
        _ACTIVE_THREADS.discard(thread)
    thread.finished.connect(_cleanup)
    thread.start()
    return thread
