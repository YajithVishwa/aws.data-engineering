import os
import threading
import time

class UploadProgressTracker:
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.total_bytes = os.path.getsize(file_path)
        self.uploaded_bytes = 0
        self.start_time = time.perf_counter()
        self._lock = threading.Lock()

    def __call__(self, bytes_amount: int):
        with self._lock:
            self.uploaded_bytes += bytes_amount

    def summary(self) -> dict:
        elapsed = max(time.perf_counter() - self.start_time, 1e-6)
        mb_uploaded = self.uploaded_bytes / (1024 * 1024)
        speed_mbps = mb_uploaded / elapsed
        return {
            "file": self.file_path,
            "total_bytes": self.total_bytes,
            "uploaded_bytes": self.uploaded_bytes,
            "elapsed_seconds": round(elapsed, 3),
            "speed_mb_per_sec": round(speed_mbps, 2),
        }