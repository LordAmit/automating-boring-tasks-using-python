"""On-disk index of the images in the landscape/ and portrait/ folders of
one root folder.

Listing a large folder on a network share is slow, and reading each file's
modified time is slower. This module keeps the image list (relative path,
modified time, size) and each folder's own modified time in a JSON file on
the local disk, so the viewer can start, filter and sort without reading the
share again. A folder is listed again only when its modified time differs
from the recorded one.

The file lives in the user's own temp folder, which the operating system
clears by itself, so the index is never kept for an unlimited time. When it
has been cleared, the next start builds it again.

The module has no Qt dependency. Scanning runs in a plain thread that never
touches an ImageIndex; it posts its results to a queue, and the caller
applies them from its own thread with ImageIndex.apply.
"""
import hashlib
import json
import os
import queue
import tempfile
import threading
from typing import Dict, List, Optional, Tuple

import custom_log as l

FORMAT_VERSION = 1
# The only folders of the root that are scanned, with everything below
# them. The root's own files and its other folders are never listed.
IMAGE_FOLDERS = ("landscape", "portrait")
# Dates are posted to the caller in chunks of this many files, so a long
# first read is saved as it goes.
DATE_CHUNK = 1000

# The user's own temp folder ($TMPDIR): private to the user, and cleared by
# the operating system. Tests point this at a folder of their own.
cache_dir = os.path.join(tempfile.gettempdir(), "image_in_window_screensaver")

# (modified time, size); both None until the file has been read once.
Entry = Tuple[Optional[float], Optional[int]]
NO_DATES: Entry = (None, None)

_indexes: Dict[str, "ImageIndex"] = {}


def is_image_name(filename: str) -> bool:
    return (filename.endswith('jpg') or
            filename.endswith('.png') or
            filename.endswith('.bmp') or
            filename.endswith('.jpeg'))


def cache_file_for(root: str) -> str:
    absolute = os.path.abspath(root)
    digest = hashlib.sha1(absolute.encode("utf-8")).hexdigest()[:16]
    name = os.path.basename(absolute) or "root"
    return os.path.join(cache_dir, "{}-{}.json".format(name, digest))


def get_index(root: str) -> "ImageIndex":
    """Return the index for root, loading it from disk or building it on the
    first call. Later calls in the same process return the same object."""
    key = os.path.abspath(root)
    if key not in _indexes:
        index = ImageIndex(root)
        if not index.load():
            l.log("no usable index for " + root + ", listing the folder")
            index.build()
        _indexes[key] = index
    return _indexes[key]


def _join_rel(rel_dir: str, name: str) -> str:
    return name if rel_dir == "" else rel_dir + "/" + name


def _list_folder(abs_dir: str) -> Tuple[List[str], List[str]]:
    """Image file names and subfolder names directly inside abs_dir.
    Symlinked folders are skipped, as os.walk does by default."""
    names, subdirs = [], []
    with os.scandir(abs_dir) as entries:
        for entry in entries:
            if entry.is_dir():
                if not entry.is_symlink():
                    subdirs.append(entry.name)
            elif is_image_name(entry.name):
                names.append(entry.name)
    return names, subdirs


def _image_folders(root: str) -> List[str]:
    """The IMAGE_FOLDERS that exist in root. Symlinks are skipped, as in
    _list_folder."""
    found = []
    for name in IMAGE_FOLDERS:
        path = os.path.join(root, name)
        if os.path.isdir(path) and not os.path.islink(path):
            found.append(name)
    return found


def plan_refresh(root: str, folders: Dict[str, float],
                 images: Dict[str, Entry], full: bool = False
                 ) -> Optional[Tuple[Dict[str, float], Dict[str, Entry],
                                     List[str]]]:
    """Compare the recorded folders and images with the disk.

    Only the IMAGE_FOLDERS of root are scanned. An image recorded anywhere
    else by an older index is dropped.

    Returns (folders, images, to_read): the new folder and image tables, and
    the relative paths whose date and size still have to be read. Returns
    None when root cannot be reached, so an unmounted share never empties the
    index. With full=False a folder is listed only when its modified time
    changed, and known files keep their recorded date. With full=True every
    folder is listed and every file is read again.
    """
    if not os.path.isdir(root):
        return None

    by_folder: Dict[str, Dict[str, Entry]] = {}
    for rel, entry in images.items():
        rel_dir, _, name = rel.rpartition("/")
        by_folder.setdefault(rel_dir, {})[name] = entry
    children: Dict[str, List[str]] = {}
    for rel_dir in folders:
        if rel_dir != "":
            parent, _, name = rel_dir.rpartition("/")
            children.setdefault(parent, []).append(name)

    new_folders: Dict[str, float] = {}
    new_images: Dict[str, Entry] = {}
    pending = [""]
    while pending:
        rel_dir = pending.pop()
        abs_dir = os.path.join(root, rel_dir) if rel_dir else root
        known = by_folder.get(rel_dir, {})
        try:
            # Read the folder's time before listing it, so a file added
            # during the listing changes the time for the next refresh.
            mtime = os.stat(abs_dir).st_mtime
            if rel_dir == "":
                names, subdirs = [], _image_folders(root)
            elif full or folders.get(rel_dir) != mtime:
                names, subdirs = _list_folder(abs_dir)
            else:
                names, subdirs = list(known), children.get(rel_dir, [])
        except (FileNotFoundError, PermissionError) as error:
            if rel_dir == "":
                return None
            l.log("skipping folder {}: {}".format(abs_dir, error))
            continue
        new_folders[rel_dir] = mtime
        for name in names:
            new_images[_join_rel(rel_dir, name)] = known.get(name, NO_DATES)
        pending.extend(_join_rel(rel_dir, subdir) for subdir in subdirs)

    if full:
        to_read = list(new_images)
    else:
        to_read = [rel for rel, entry in new_images.items()
                   if entry[0] is None]
    return new_folders, new_images, to_read


def read_dates(root: str, rel_paths: List[str]) -> Dict[str, Entry]:
    """Modified time and size for each path. A file that cannot be read is
    left out."""
    dates: Dict[str, Entry] = {}
    for rel in rel_paths:
        try:
            status = os.stat(os.path.join(root, rel))
        except OSError:
            continue
        dates[rel] = (status.st_mtime, status.st_size)
    return dates


def start_refresh(index: "ImageIndex", full: bool = False) -> "queue.Queue":
    """Compare index with the disk in a background thread.

    Returns a queue of messages for ImageIndex.apply, in this order:
    ("structure", folders, images) when the file list changed, then zero or
    more ("dates", {path: (mtime, size)}), then ("done",). On failure the
    last message is ("error", text) instead.
    """
    messages: "queue.Queue" = queue.Queue()
    folders, images = index.snapshot()
    thread = threading.Thread(
        target=_run_refresh,
        args=(index.root, folders, images, full, messages),
        daemon=True)
    thread.start()
    return messages


def _run_refresh(root: str, folders: Dict[str, float],
                 images: Dict[str, Entry], full: bool,
                 messages: "queue.Queue") -> None:
    try:
        plan = plan_refresh(root, folders, images, full)
        if plan is None:
            messages.put(("error", "folder not reachable: " + root))
            return
        new_folders, new_images, to_read = plan
        if new_folders != folders or new_images != images:
            messages.put(("structure", new_folders, new_images))
        for start in range(0, len(to_read), DATE_CHUNK):
            messages.put(
                ("dates", read_dates(root, to_read[start:start + DATE_CHUNK])))
        messages.put(("done",))
    except OSError as error:
        messages.put(("error", str(error)))


class ImageIndex:
    def __init__(self, root: str):
        self.root = root
        self.path = cache_file_for(root)
        self.folders: Dict[str, float] = {}   # relative folder -> mtime
        self.images: Dict[str, Entry] = {}    # relative path -> (mtime, size)
        # Paths removed while a refresh is running; the refresh started from
        # an older copy and must not bring them back.
        self._forgotten = set()

    def load(self) -> bool:
        try:
            with open(self.path, encoding="utf-8") as cache_file:
                data = json.load(cache_file)
            if data["version"] != FORMAT_VERSION:
                return False
            folders = {str(rel): float(mtime)
                       for rel, mtime in data["folders"].items()}
            images = {item["path"]: (item["mtime"], item["size"])
                      for item in data["images"]}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return False
        self.folders, self.images = folders, images
        return True

    def save(self) -> None:
        data = {
            "version": FORMAT_VERSION,
            "root": os.path.abspath(self.root),
            "folders": self.folders,
            "images": [{"path": rel, "mtime": entry[0], "size": entry[1]}
                       for rel, entry in self.images.items()],
        }
        temp_path = self.path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(temp_path, "w", encoding="utf-8") as cache_file:
                json.dump(data, cache_file)
            os.replace(temp_path, self.path)
        except OSError as error:
            l.log("could not save image index: {}".format(error))

    def build(self) -> None:
        """List the IMAGE_FOLDERS trees, names only, and save. Dates are read
        later by a refresh."""
        plan = plan_refresh(self.root, {}, {}, full=True)
        if plan is None:
            return
        self.folders, self.images, _ = plan
        self.save()

    def entries(self, prefix: str = ""
                ) -> List[Tuple[str, Optional[float], Optional[int]]]:
        """(absolute path, mtime, size) for every image whose relative path
        starts with prefix, for example "landscape/"."""
        return [(os.path.join(self.root, rel), entry[0], entry[1])
                for rel, entry in self.images.items()
                if rel.startswith(prefix)]

    def missing_dates(self) -> int:
        return sum(1 for entry in self.images.values() if entry[0] is None)

    def forget(self, image_path: str) -> None:
        """Drop one image, given by absolute path, and save."""
        rel = os.path.relpath(image_path, self.root).replace(os.sep, "/")
        self._forgotten.add(rel)
        if rel in self.images:
            del self.images[rel]
            self.save()

    def snapshot(self) -> Tuple[Dict[str, float], Dict[str, Entry]]:
        """Copies for a refresh thread to read."""
        self._forgotten.clear()
        return dict(self.folders), dict(self.images)

    def apply(self, message: tuple) -> str:
        """Apply one message from start_refresh and save. Returns the
        message kind."""
        kind = message[0]
        if kind == "structure":
            self.folders = message[1]
            self.images = {rel: entry for rel, entry in message[2].items()
                           if rel not in self._forgotten}
            self.save()
        elif kind == "dates":
            for rel, entry in message[1].items():
                if rel in self.images:
                    self.images[rel] = entry
            self.save()
        return kind
