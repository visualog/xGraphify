"""Readonly source graph -> automatically refreshed, isolated HTML cache.

No conversations, canonical bodies, configuration or source files are copied.
"""
from pathlib import Path
import threading
import os
import fcntl

import activity
import native_builder as builder

DISPLAY_FILES = ('graphify-out/graph.json', 'graphify-out/.graphify_analysis.json',
                 'graphify-out/.graphify_labels.json', 'graphify-out/GRAPH_REPORT.md',
                 'runtime/assets/vis-network.min.js', 'input/projects.json', 'graphify-out/graph.html')


class Mirror:
    def __init__(self, source, destination):
        self.source, self.destination = Path(source).absolute(), Path(destination).absolute()
        if self.source == self.destination or self.source in self.destination.parents:
            raise ValueError('Live preview cache must be outside source root')
        if any(p.is_symlink() for p in (self.source, *self.source.parents, self.destination, *self.destination.parents)):
            raise ValueError('Refuse symlink source/cache')
        self.stamp = None
        self.lock = threading.Lock()

    def refresh(self):
        with self.lock:
            # The same writer lock used by the source builder gives a consistent
            # display generation. It does not edit its files or rebuild sources.
            lock = self.source / "runtime/writer.lock"
            activity.regular(lock)
            with os.fdopen(os.open(lock, os.O_RDONLY | os.O_NOFOLLOW), "r") as stream:
                fcntl.flock(stream.fileno(), fcntl.LOCK_SH)
                raw_graph = activity.regular(self.source / DISPLAY_FILES[0])
                stamp = activity.digest(raw_graph)
                if self.stamp == stamp:
                    return False
                payload = {rel: activity.regular(self.source / rel) for rel in DISPLAY_FILES}
            for relative, raw in payload.items():
                target = self.destination / relative
                if any(p.is_symlink() for p in (target, *target.parents)):
                    raise ValueError('Refuse symlink cache output')
                target.parent.mkdir(parents=True, exist_ok=True)
                builder.atomic_bytes(target, raw)
            builder.export_html(self.destination)
            self.stamp = stamp
            return True
