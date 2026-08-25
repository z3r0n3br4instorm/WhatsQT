"""
Thread management utilities for WhatsQT.
Guarantees running QThread instances are never garbage collected while active.
"""

from PyQt6.QtCore import QThread, pyqtSignal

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

def run_in_background(fn, *args, on_success=None, on_error=None, **kwargs):
    """
    Runs any callable function in a dedicated background QThread and dispatches
    results back to Qt signals without blocking the GUI event loop.
    """
    class SimpleWorker(QThread):
        success = pyqtSignal(object)
        error = pyqtSignal(Exception)

        def run(self):
            try:
                res = fn(*args, **kwargs)
                self.success.emit(res)
            except Exception as e:
                self.error.emit(e)

    worker = SimpleWorker()
    if on_success:
        worker.success.connect(on_success)
    if on_error:
        worker.error.connect(on_error)
    return safe_start_thread(worker)
