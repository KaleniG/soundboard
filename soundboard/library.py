"""The sound folder: audio files in it (and in its first-level folders) are the sounds.

Names, shortcuts and volumes live in <folder>/.soundboard.json, keyed by the
file's path relative to the folder, so they travel with the folder.
"""

import json
import os
import uuid

from gi.repository import Gio, GLib, GObject

META = ".soundboard.json"
AUDIO_EXTS = {
    ".mp3", ".ogg", ".oga", ".opus", ".wav", ".flac", ".m4a", ".aac", ".wma",
    ".webm", ".mka", ".aif", ".aiff", ".mp4", ".spx", ".ac3",
}


def _is_audio(path):
    if os.path.splitext(path)[1].lower() in AUDIO_EXTS:
        return True
    content_type, _ = Gio.content_type_guess(path, None)
    return bool(content_type) and Gio.content_type_is_a(content_type, "audio/*")


def _unique(directory, name):
    stem, ext = os.path.splitext(name)
    candidate, n = name, 2
    while os.path.exists(os.path.join(directory, candidate)):
        candidate = f"{stem} ({n}){ext}"
        n += 1
    return os.path.join(directory, candidate)


def clean_name(name):
    return name.replace("/", "-").strip().lstrip(".").strip()


class Clip:
    __slots__ = ("id", "rel", "folder", "name", "shortcut", "volume", "path")

    def __init__(self, root, rel, meta):
        self.rel = rel
        self.folder = os.path.dirname(rel)
        self.path = os.path.join(root, rel)
        self.id = meta.get("id") or uuid.uuid4().hex[:12]
        self.name = meta.get("name") or os.path.splitext(os.path.basename(rel))[0]
        self.shortcut = meta.get("shortcut") or ""
        self.volume = float(meta.get("volume", 1.0))

    def key(self):
        return (self.id, self.rel, self.name, self.shortcut)


class Library(GObject.Object):
    __gsignals__ = {"changed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, root):
        super().__init__()
        self.root = ""
        self.folders = []
        self.clips = {}
        self._monitors = []
        self._rescan_source = 0
        self._signature = None
        self.set_root(root)

    # ---- reading ------------------------------------------------------
    def set_root(self, root):
        self.root = os.path.abspath(os.path.expanduser(root))
        os.makedirs(self.root, exist_ok=True)
        self._signature = None
        self.rescan()

    def _load_meta(self):
        try:
            with open(os.path.join(self.root, META), encoding="utf-8") as f:
                data = json.load(f)
            clips = data.get("clips", {}) if isinstance(data, dict) else {}
            return {k: v for k, v in clips.items() if isinstance(v, dict)}
        except (OSError, ValueError):
            return {}

    def _save(self):
        data = {"version": 1, "clips": {
            c.rel: {"id": c.id, "name": c.name, "shortcut": c.shortcut, "volume": round(c.volume, 3)}
            for c in sorted(self.clips.values(), key=lambda c: c.rel)
        }}
        path = os.path.join(self.root, META)
        tmp = path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            os.replace(tmp, path)
        except OSError:
            pass

    def rescan(self):
        meta = self._load_meta()
        folders, clips, seen_ids = [], {}, set()

        def add(rel):
            clip = Clip(self.root, rel, meta.get(rel, {}))
            while clip.id in seen_ids:
                clip.id = uuid.uuid4().hex[:12]
            seen_ids.add(clip.id)
            clips[clip.id] = clip

        try:
            entries = list(os.scandir(self.root))
        except OSError:
            entries = []
        for entry in entries:
            if entry.name.startswith("."):
                continue
            if entry.is_dir():
                folders.append(entry.name)
                try:
                    for sub in os.scandir(entry.path):
                        if not sub.name.startswith(".") and sub.is_file() and _is_audio(sub.path):
                            add(os.path.join(entry.name, sub.name))
                except OSError:
                    pass
            elif entry.is_file() and _is_audio(entry.path):
                add(entry.name)

        self.folders = sorted(folders, key=str.casefold)
        self.clips = clips
        if set(meta) != {c.rel for c in clips.values()} or any(
                meta[c.rel].get("id") != c.id for c in clips.values()):
            self._save()
        self._watch()

        signature = (tuple(self.folders), tuple(sorted(c.key() for c in clips.values())))
        if signature != self._signature:
            self._signature = signature
            self.emit("changed")

    def _watch(self):
        for monitor in self._monitors:
            monitor.cancel()
        self._monitors = []
        for path in [self.root] + [os.path.join(self.root, f) for f in self.folders]:
            try:
                monitor = Gio.File.new_for_path(path).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
            except GLib.Error:
                continue
            monitor.connect("changed", self._on_monitor)
            self._monitors.append(monitor)

    def _on_monitor(self, _monitor, file, _other, _event):
        name = file.get_basename() or ""
        if name.startswith(META):
            return
        if self._rescan_source:
            GLib.source_remove(self._rescan_source)
        self._rescan_source = GLib.timeout_add(300, self._delayed_rescan)

    def _delayed_rescan(self):
        self._rescan_source = 0
        self.rescan()
        return GLib.SOURCE_REMOVE

    def get(self, clip_id):
        return self.clips.get(clip_id)

    def clips_in(self, folder):
        return sorted((c for c in self.clips.values() if c.folder == folder),
                      key=lambda c: c.name.casefold())

    # ---- per-sound edits -------------------------------------------------
    def _changed(self):
        self._save()
        self._signature = (tuple(self.folders), tuple(sorted(c.key() for c in self.clips.values())))
        self.emit("changed")

    def rename(self, clip_id, name):
        clip = self.clips.get(clip_id)
        name = name.strip()
        if clip and name and name != clip.name:
            clip.name = name
            self._changed()

    def set_volume(self, clip_id, volume):
        clip = self.clips.get(clip_id)
        if clip:
            clip.volume = volume
            self._save()

    def set_shortcut(self, clip_id, accel):
        """Returns the name of the sound that had this shortcut before, if any."""
        clip = self.clips.get(clip_id)
        if not clip:
            return None
        previous = None
        if accel:
            for other in self.clips.values():
                if other is not clip and other.shortcut == accel:
                    other.shortcut = ""
                    previous = other.name
        clip.shortcut = accel
        self._changed()
        return previous

    def clear_shortcut_everywhere(self, accel):
        hit = False
        for clip in self.clips.values():
            if accel and clip.shortcut == accel:
                clip.shortcut = ""
                hit = True
        if hit:
            self._changed()

    def trash(self, clip_id):
        clip = self.clips.get(clip_id)
        if clip:
            Gio.File.new_for_path(clip.path).trash(None)
            self.rescan()

    # ---- folders -------------------------------------------------------
    def create_folder(self, name):
        name = clean_name(name)
        if not name:
            return None
        path = _unique(self.root, name)
        os.makedirs(path)
        self.rescan()
        return os.path.basename(path)

    def rename_folder(self, old, new):
        new = clean_name(new)
        if not new or new == old:
            return
        target = _unique(self.root, new)
        os.rename(os.path.join(self.root, old), target)
        new = os.path.basename(target)
        # carry names/shortcuts over to the new paths before rescanning
        for clip in self.clips.values():
            if clip.folder == old:
                clip.rel = os.path.join(new, os.path.basename(clip.rel))
                clip.folder = new
        self._save()
        self.rescan()

    def trash_folder(self, folder):
        Gio.File.new_for_path(os.path.join(self.root, folder)).trash(None)
        self.rescan()

    # ---- importing -----------------------------------------------------
    def import_files(self, files, folder=""):
        """Copies dropped/chosen files into `folder` ("" = the sound folder itself).

        A dropped directory becomes a new folder when dropped on the sound folder,
        and is merged into the target when dropped on an existing folder.
        Returns (added, skipped).
        """
        added = skipped = 0
        target_dir = os.path.join(self.root, folder)
        os.makedirs(target_dir, exist_ok=True)

        for gfile in files:
            path = gfile.get_path()
            if path and os.path.isdir(path):
                if folder:
                    dest_dir = target_dir
                else:
                    dest_dir = _unique(self.root, clean_name(os.path.basename(path.rstrip("/"))) or "Sounds")
                    os.makedirs(dest_dir)
                for dirpath, dirnames, filenames in os.walk(path):
                    dirnames[:] = [d for d in dirnames if not d.startswith(".")]
                    for name in sorted(filenames):
                        src = os.path.join(dirpath, name)
                        if _is_audio(src):
                            added += self._copy(Gio.File.new_for_path(src), dest_dir, name)
                        else:
                            skipped += 1
                continue

            name = gfile.get_basename() or "Sound"
            if not _is_audio(name):
                try:
                    info = gfile.query_info("standard::content-type", Gio.FileQueryInfoFlags.NONE, None)
                    ok = Gio.content_type_is_a(info.get_content_type() or "", "audio/*")
                except GLib.Error:
                    ok = False
                if not ok:
                    skipped += 1
                    continue
            added += self._copy(gfile, target_dir, name)

        self.rescan()
        return added, skipped

    @staticmethod
    def _copy(gfile, dest_dir, name):
        dest = Gio.File.new_for_path(_unique(dest_dir, clean_name(name) or "Sound"))
        try:
            gfile.copy(dest, Gio.FileCopyFlags.NONE, None, None, None)
            return 1
        except GLib.Error:
            return 0
