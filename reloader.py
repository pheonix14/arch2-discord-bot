import asyncio
import os
import sys
import threading
from typing import Any, Dict, Set

from watchdog.events import (
    EVENT_TYPE_CREATED,
    EVENT_TYPE_DELETED,
    EVENT_TYPE_MODIFIED,
    EVENT_TYPE_MOVED,
    FileSystemEvent,
    FileSystemEventHandler,
)
from watchdog.observers import Observer

ALLOWED_EVENTS = {
    EVENT_TYPE_CREATED,
    EVENT_TYPE_DELETED,
    EVENT_TYPE_MODIFIED,
    EVENT_TYPE_MOVED,
}


class _HotReloadHandler(FileSystemEventHandler):
    """Debounced watchdog handler reacting strictly to actual file writes/deletes."""

    def __init__(self, engine: Any, debounce_seconds: float = 0.8):
        super().__init__()
        self.engine = engine
        self.debounce_seconds = debounce_seconds
        self._lock = threading.Lock()
        self._timer: Any = None
        self._pending_areas: Set[str] = set()
        self._mtimes: Dict[str, int] = {}

    def _classify_path(self, src_path: str) -> str:
        rel = os.path.relpath(os.path.abspath(src_path), self.engine.base_dir)
        parts = rel.split(os.sep)
        if not parts:
            return ""
        top = parts[0]
        if rel == os.path.join("config", "settings.json"):
            return "config"
        if not src_path.endswith(".py"):
            return ""
        if "__pycache__" in parts or os.path.basename(src_path).startswith("."):
            return ""
        if len(parts) == 1 and parts[0] in (
            "engine.py",
            "helper.py",
            "command.py",
            "slash.py",
            "plugin.py",
            "logger.py",
            "reloader.py",
            "main.py",
        ):
            return "core"
        if top in ("commands", "plugins", "slash_commands"):
            return top
        if top in (
            "eco",
            "rank",
            "grabber",
            "pogo_link",
            "profile",
            "shop",
            "quiz",
            "storage",
        ):
            return "modules"
        return ""

    def _has_real_change(self, src_path: str, event_type: str) -> bool:
        abs_path = os.path.abspath(src_path)
        if event_type == EVENT_TYPE_DELETED:
            self._mtimes.pop(abs_path, None)
            return True
        try:
            mtime_ns = os.stat(abs_path).st_mtime_ns
        except OSError:
            return False
        prev = self._mtimes.get(abs_path)
        if prev == mtime_ns:
            return False
        self._mtimes[abs_path] = mtime_ns
        return True

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory or event.event_type not in ALLOWED_EVENTS:
            return
        target_path = getattr(event, "dest_path", None) or event.src_path
        area = self._classify_path(target_path)
        if not area:
            return
        if not self._has_real_change(target_path, event.event_type):
            return

        with self._lock:
            self._pending_areas.add(area)
            if self._timer is not None:
                self._timer.cancel()
            self._timer = threading.Timer(self.debounce_seconds, self._flush)
            self._timer.daemon = True
            self._timer.start()

    def _flush(self) -> None:
        with self._lock:
            areas = set(self._pending_areas)
            self._pending_areas.clear()
            self._timer = None

        if not areas:
            return

        loop = getattr(self.engine.bot, "loop", None)
        if loop is None or loop.is_closed():
            return

        asyncio.run_coroutine_threadsafe(self.engine.apply_hot_reload(areas), loop)


class WatchdogReloader:
    """Manages watchdog file observer for zero-downtime hot reloading."""

    def __init__(self, engine: Any):
        self.engine = engine
        self.observer: Any = None
        self.handler = _HotReloadHandler(engine)

    def _seed_mtimes(self, watch_dirs: list[str]) -> None:
        for folder in watch_dirs:
            root_path = os.path.join(self.engine.base_dir, folder)
            if not os.path.isdir(root_path):
                continue
            if folder == ".":
                for fname in os.listdir(root_path):
                    fpath = os.path.join(root_path, fname)
                    if os.path.isfile(fpath) and self.handler._classify_path(fpath):
                        try:
                            self.handler._mtimes[os.path.abspath(fpath)] = os.stat(fpath).st_mtime_ns
                        except OSError:
                            pass
                continue
            for dirpath, dirs, files in os.walk(root_path):
                dirs[:] = [d for d in dirs if d != "__pycache__"]
                for fname in files:
                    fpath = os.path.join(dirpath, fname)
                    if self.handler._classify_path(fpath):
                        try:
                            self.handler._mtimes[os.path.abspath(fpath)] = os.stat(fpath).st_mtime_ns
                        except OSError:
                            pass

    def start(self) -> None:
        if self.observer is not None:
            return
        watch_dirs = [
            ".",
            "commands",
            "plugins",
            "slash_commands",
            "config",
            "eco",
            "rank",
            "grabber",
            "pogo_link",
            "profile",
            "shop",
            "quiz",
            "storage",
        ]
        self._seed_mtimes(watch_dirs)
        self.observer = Observer()
        for folder in watch_dirs:
            path = os.path.join(self.engine.base_dir, folder)
            if os.path.isdir(path):
                recursive = folder != "."
                self.observer.schedule(self.handler, path, recursive=recursive)

        self.observer.daemon = True
        self.observer.start()
        self.engine.logger.info("Watchdog hot-reloader started.")

    def stop(self) -> None:
        if self.observer is None:
            return
        self.observer.stop()
        self.observer.join(timeout=3.0)
        self.observer = None
        self.engine.logger.info("Watchdog hot-reloader stopped.")


def purge_feature_modules() -> None:
    """Clear cached feature package imports so updated modules reload cleanly."""
    prefixes = (
        "eco",
        "rank",
        "grabber",
        "pogo_link",
        "profile",
        "shop",
        "quiz",
        "storage",
    )
    for mod_name in list(sys.modules.keys()):
        if mod_name in prefixes or mod_name.startswith(tuple(f"{p}." for p in prefixes)):
            sys.modules.pop(mod_name, None)
