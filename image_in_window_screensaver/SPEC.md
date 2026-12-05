# Spec: image_in_window_screensaver (No Nonsense Image Viewer / Screensaver)

Status: DRAFT, awaiting approval. Spec lives next to the code it describes
(co-located spec pattern). Plan and task list for this module go in
`image_in_window_screensaver/tasks/plan.md` and
`image_in_window_screensaver/tasks/todo.md`, not at the repository root.

## Objective

A keyboard-driven image viewer and slideshow for macOS, built on Qt via
`qtpy`. The single user is the repository owner. It points at a root folder
that holds `landscape/` and `portrait/` subfolders, loads every image under
them into memory as a list of paths, and lets the user step, shuffle, sort,
filter, trash, bookmark and reveal images with single keys. A timer advances
the slideshow at a user-adjustable interval.

This spec is the baseline for an existing, working tool. Its first job is to
state what the tool is supposed to do today so that later changes have
acceptance criteria. Known gaps between the readme and the code are listed
under Open Questions, not silently fixed.

### User stories

- As the owner, I start the viewer on a folder and it shows a random image,
  then advances automatically every 300 seconds by default.
- As the owner, I control everything from the keyboard without a toolbar.
- As the owner, I can filter to landscape or portrait only, sort by date,
  reverse, and return to the image where the shuffle started.
- As the owner, I can set a home image with `--start_image`. Filtering with
  `1` or `2` jumps back to it. `b` and `0` are a separate bookmark pair for
  recovering my place.
- As the owner, I can send the current image to Trash (recoverable) and open
  its folder in Finder.

## Tech Stack

- Python 3.11 in a pinned venv (the machine's default `python3` is 3.14)
- `qtpy` 2.4.3 over `PySide6-Essentials` 6.12.0 (all code imports Qt
  through `qtpy`). Changed from `PySide2` 5.15.2.1 on 2026-12-01 because
  PySide2 has no wheel for Apple Silicon.
- `Send2Trash` 1.8.0 for recoverable delete
- `unittest` from the standard library for tests
- `compress_images.py` shells out to ImageMagick `convert` and `mv`

Pinned versions are in `requirements.txt`.

## Commands

All commands run from `image_in_window_screensaver/`. The venv is not in
git; create it first. On 2026-12-01 the setup, run and test commands were
executed on the owner's arm64 Mac (run: headless, on a local demo folder).

```sh
# one-time setup
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt

# run
.venv/bin/python main_window.py --path ~/Pictures/somefolder/ [--start_image <file>] [--ignore word1,word2] [--mount_url smb://server/share]

# tests (headless Qt)
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -t . -v

# install as a macOS app: builds "Image Viewer.app" in /Applications; the
# app runs runme.sh. `make uninstall` removes it.
make install

# compress oversized images (requires ImageMagick)
.venv/bin/python compress_images.py --path <folder>/landscape/ --backup <backup_folder>/
```

There is no build step and no configured linter. `runme.sh` is the owner's
personal launcher: it holds the absolute paths and the `--path` of this
machine, and the installed app starts the viewer through it. `compressme.sh`
hardcodes `/Users/amitseal/...` paths that do not exist on this machine.

## Project Structure

```
image_in_window_screensaver/
  SPEC.md                 -> this file (co-located spec)
  tasks/                  -> plan.md and todo.md once the spec is approved
  main_window.py          -> entry point; creates QApplication, checks --path, creates ImageWidget
  mount_prompt.py         -> start-up dialog when --path cannot be reached: Mount / Retry / Quit
  share_mounter.py        -> mounts the share given by --mount_url and waits for the folder; no Qt
  image_widget.py         -> ImageWidget: list state, key handling, timer, display
  file_walker.py          -> walk(): reads image paths from the index, filters, sorts
  image_index_cache.py    -> on-disk index of image paths, dates and sizes; background refresh
  image_trash.py          -> recoverable delete: system Trash, or a holding folder on volumes without one; no Qt
  argument_handler.py     -> argparse wrapper with lazy module-level cache
  bad_practise_global.py  -> mutable module globals: pause bounds, autoplay, shuffle
  custom_log.py           -> thin logging.debug wrapper
  compress_images.py      -> companion CLI: compress + back up images over 5 MB
  main_level_widget.py    -> fully commented out, unused
  top_level_widget.py     -> fully commented out, unused
  Makefile                -> `make install` / `make uninstall` for the macOS app
  macos_app/Info.plist    -> template for the app bundle built by `make install`
  runme.sh                -> owner's launcher; the installed app runs it
  tests/                  -> unittest cases; one module per source module
  readme.md               -> user-facing docs and the keyboard map
```

## Code Style

Modules are flat, functions and attributes are `snake_case`, private widget
state is prefixed with an underscore, and logging goes through the
`custom_log` alias `l`. Type hints are used on signatures. New code follows
the existing pattern:

```python
def image_next(self, step: int = 1) -> None:
    l.log("next")
    self._current_index += step
    if self._current_index >= len(self._all_images):
        self._current_index = 0
    self._set_image(self._current_index)
```

Conventions to keep:

- Import Qt through `qtpy`, never a binding such as `PySide6` directly, so the binding can be
  swapped without touching widget code.
- Keyboard bindings live only in `ImageWidget.keyReleaseEvent`; the readme
  Shortcuts table must match it one for one.
- Image list state (`_all_images`, `_current_index`, `_shuffle_start_index`)
  is owned by `ImageWidget`; `file_walker` is stateless apart from
  `current_mode`.
- Only `image_index_cache` lists folders or reads file dates and sizes, and
  it imports no Qt. Its scan thread never touches an `ImageIndex`; results
  reach the GUI thread through a queue and are applied there.
- No `print` for diagnostics; use `l.log`.

## Testing Strategy

- Framework: standard library `unittest`, discovered from `tests/`.
- Run headless with `QT_QPA_PLATFORM=offscreen`; a `QApplication` is created
  once per test class in `setUpClass`.
- Pure logic (index wrap-around, sort, filter, ignore-word matching, timer
  bounds) gets unit tests with no filesystem beyond `tmp_path`-style temp
  dirs created in the test.
- Widget behavior is tested by constructing `ImageWidget` against a temp
  folder of tiny generated images and sending `QKeyEvent`s, not by manual
  clicking.
- Coverage target: every public method on `ImageWidget` and every branch of
  `file_walker.walk` has at least one test. No numeric threshold is enforced.
- Test modules are named after the module under test. (The widget tests
  that used to sit in `tests/test_file_walker.py` moved to
  `tests/test_image_widget.py` on 2026-12-01.)
- Tests that build an index set `image_index_cache.cache_dir` to a folder
  of their own, so no test writes to the real index location.

## Boundaries

- Always: run the test command above before committing; keep readme
  Shortcuts in sync with `keyReleaseEvent`; use `image_trash.move_to_trash`,
  never `os.remove`, for user images; create temp folders for tests instead of
  touching `~/Pictures`.
- Ask first: swapping the Qt binding; adding or removing a dependency;
  changing any existing key binding; changing default pause, autoplay or
  shuffle settings; deleting the two commented-out widget files.
- Never: run `compress_images.py` or any delete path against a real photo
  folder during development; commit a venv or personal absolute paths; remove
  a failing test to get green.

## Success Criteria (baseline)

1. A fresh clone plus the setup commands above yields a venv where the test
   command exits 0.
2. `main_window.py --path <folder>` on a folder containing `landscape/` and
   `portrait/` with jpg, jpeg, png and bmp files opens a window showing one
   image, with the window title containing the image path.
3. Every key in the readme Shortcuts table performs the described action, and
   every handled key in `keyReleaseEvent` appears in the readme.
4. Next and previous wrap at both ends without raising `IndexError` for a
   list of length 1, 2 and 50.
5. `Delete` moves the file to Trash (or to the holding folder, see "Feature:
   holding folder for deleted images"), removes it from the list, and shows the
   next image; the app does not crash when the last remaining image is
   deleted.
6. Pause interval never leaves the range `[least_pause_secs,
   max_pause_secs]` regardless of key sequence.
7. Filtering with `1` or `2` reloads the filtered list and jumps to the home
   image given by `--start_image`. If no home image was given, or it is not
   in the filtered set, the first image of the filtered list is shown.
8. Pressing `3` reloads the unfiltered list, reshuffles it when
   shuffle-on-start is on, shows index 0, and clears the active filter so a
   later `d` or `e` sort applies to all images.
9. A bookmark set with `b` is stored as a path and survives `s`, `1`, `2`,
   `3`, `r`, `d` and `e`. `0` always returns to it. If it is not in the
   current filtered list, index 0 is shown. With no bookmark set, `0` goes to
   the shuffle start image as before.

## Feature: keymap overlay (approved 2026-10-17)

Pressing `?` shows the keyboard shortcut list as an overlay panel drawn
inside the viewer window, on top of the image. `Esc` hides it.

Acceptance criteria:

1. `?` shows the overlay in both windowed and fullscreen mode; `Esc` hides it.
2. The slideshow keeps advancing underneath, and every other key keeps
   working while the overlay is visible.
3. The overlay text is a hand-maintained key/description list in
   `image_widget.py`, rendered as a two-column table, and matches the readme
   Shortcuts table one for one.
4. The overlay resizes with the window.

Out of scope: pausing the slideshow, a separate draggable window, mouse
interaction with the overlay, `?` toggling itself closed, readme generation.

## Feature: delay toast (approved 2026-10-17)

Whenever the slideshow delay changes (`=`, `-`, `+`, `_`, `t`, `y`), the new
value is shown as a translucent label at the bottom center of the window and
hides on its own after 2 seconds. `p` shows "playing" or "paused" in the
same toast.

Acceptance criteria:

1. Every delay key shows the toast with the new value in seconds; `p`
   shows the new play state.
2. The toast hides 2 seconds after the last press. Fast repeated presses
   update the same toast and restart the countdown; there is never more than
   one toast.
3. The toast never blocks keys or mouse input and does not affect the
   slideshow timer.
4. The toast stays bottom center after a resize or fullscreen toggle.

## Feature: image index cache (approved 2026-12-01)

Reason: on a network share the folder walk and the per-file date reads are
slow. Measured on the owner's NAS over SMB with 14,394 images in one folder:
about 15 s for one walk (the same on a second walk) and about 196 s to read
every file's modified time. Before this feature the walk ran on start and on
every `1`, `2`, `3`, `e` and `d`, and `e` and `d` also read every date.

The viewer keeps an index of the images under `--path` in one JSON file per
root, on the local disk at
`$TMPDIR/image_in_window_screensaver/<folder name>-<hash of path>.json`
(`tempfile.gettempdir()`, the user's own temp folder). The owner chose this
location on 2026-12-01 so that the index is not kept for an unlimited time:
the operating system clears that folder by itself, and the next start then
builds the index again as in criterion 1.
The file holds each folder's modified time and, per image, the relative
path, modified time and size. One file covers `landscape/` and `portrait/`;
`1` and `2` filter by the start of the relative path.

Changed 2026-12-04: only `landscape/` and `portrait/` of the root are
scanned, with every folder below them. The root's own files and its other
folders (for example `.viewer_trash/`) are never listed. An image that an
older index recorded anywhere else is dropped by the next refresh.

Acceptance criteria:

1. With no index file, start lists the tree once (names only), shows the
   first image, and writes the index. Dates and sizes are then read in a
   background thread and saved every 1000 files, so a run that is closed
   early continues from the saved part on the next start.
2. With an index file, start lists no folder before the first image is
   shown, and `1`, `2`, `3`, `e`, `d` list no folder and read no file date.
3. After every start a background refresh compares each indexed folder's
   modified time with the disk and lists only the folders that changed. New
   images are added to the end of the current list, images that are gone are
   removed, and the order and the image on screen are kept. A toast shows
   the counts when anything changed.
4. `u` runs a full rescan in the background: every folder is listed and
   every date read again. A toast shows `rescanning` and, at the end, the
   image count. A second `u` while a scan runs starts nothing.
5. `Delete` removes the image from the index as well as from the list.
6. An image that fails to load because its file no longer exists is dropped
   from the list and the index, and the next image is shown.
7. When the root folder cannot be reached (share not mounted), no refresh,
   rescan or failed load removes anything from the index.
8. `e` or `d` pressed while dates are still being read sorts with what is
   recorded (files without a date sort as oldest) and shows how many dates
   are left.
9. An index file that cannot be read, or has another format version, is
   rebuilt as in criterion 1.
10. The paths returned by `file_walker.walk` are the same strings as before
    the feature, so `--start_image` and `--ignore` keep working.

Known limit: a file edited in place does not change its folder's modified
time, so its recorded date stays as it was until `u` is pressed.

Out of scope: a progress bar for scans, the viewer's own expiry of index
files (left to the operating system's temp cleanup), an index
per filter mode, handling of an empty filtered list (for example `1` on an
empty `landscape/`), reading dates in bulk from the share.

## Feature: mount prompt (approved 2026-12-02)

Reason: the owner's share is not mounted automatically. Before this feature
a start with the share not mounted ended the program without any message,
because `file_walker.walk` called `exit()` when `--path` did not exist.

`--mount_url` holds the address of the share that `--path` is on, for
example `smb://server/share`. The owner's `runme.sh` passes it.

Acceptance criteria:

1. When `--path` is a folder at start, no dialog is shown and the viewer
   opens as before.
2. When `--path` is not a folder at start, a dialog is shown before the
   viewer window. It states that the image folder cannot be reached, shows
   the path, and asks whether to mount the `--mount_url` address. Its
   buttons are `Mount` and `Quit`.
3. `Mount` runs the macOS `mount volume` command on the address and shows a
   busy window while it runs. When `--path` becomes a folder, the viewer
   opens.
4. When the mount command fails, or `--path` is not a folder 30 seconds
   after `Mount` was pressed, the dialog is shown again with the reason, and
   its buttons are `Retry` and `Quit`. `Retry` mounts again, unless the
   folder has appeared in the meantime; then the viewer opens.
5. `Quit` ends the program with exit code 1.
6. Without `--mount_url` the dialog has `Quit` only and names the
   `--mount_url` argument.
7. `file_walker.walk` never ends the program. For a folder that cannot be
   reached it returns what the saved index holds, which is an empty list
   when there is no index.

Known limit: after the 30 seconds the mount command is left running, since
the user may still be typing the share's password. Not checked by a test:
a mount of a real share; the tests replace the mount command.

Out of scope: mounting when the share goes away while the viewer is open,
storing a password, mount commands for other operating systems.

## Feature: holding folder for deleted images (approved 2026-12-04)

Reason: the owner's images moved to an SMB share, and macOS keeps no Trash
for that share. `send2trash` raised `OSError: Directory not found` on every
`Delete`, the error left `keyReleaseEvent`, and the image stayed on disk,
in the list and on screen.

`image_trash.move_to_trash` first tries the system Trash. When the Trash
refuses the file, the file is moved to `.viewer_trash/` inside the `--path`
folder, next to `landscape/` and `portrait/`, under the same path it had
from `--path`. Example with `--path /Volumes/share/x/`:
`/Volumes/share/x/landscape/a.jpg` becomes
`/Volumes/share/x/.viewer_trash/landscape/a.jpg`.

Acceptance criteria:

1. On a volume with a Trash, `Delete` behaves as before and shows no toast.
2. On a volume without a Trash, `Delete` moves the file to the holding
   folder, removes it from the list and the index, shows the next image,
   and shows the toast `moved to .viewer_trash`.
3. A file already held under the same name is not replaced; the new one
   gets ` (1)`, ` (2)`, ... before its extension.
4. The move is an `os.rename` on one volume. The file is never copied and
   never removed for good.
5. When the file can be moved to neither place, the toast starts with
   `could not delete`, and the image stays on disk, in the list, in the
   index and on screen.
6. Held images do not come back into the list after a refresh or a `u`
   rescan, because the index scans only `landscape/` and `portrait/`.

Not checked by a test: a delete on a real share. Checked by hand on
2026-12-04 with a scratch text file on the owner's share.

Decided by the owner on 2026-12-04: the holding folder is inside `--path`,
not at the top of the volume, and the index scans the two image folders
only instead of skipping the holding folder by name.

Out of scope: emptying the holding folder, putting a held image back, a
size limit on the holding folder. The owner does these by hand.

## Open Questions

Discrepancies found while reading the code. Each needs a decision before it
becomes a task.

1. Resolved 2026-10-17: key `3` now reloads the unfiltered list and clears
   the filter mode (see success criterion 8).
2. Resolved 2026-10-17: `0` documented in readme Shortcuts next to `b`.
3. Resolved 2026-10-17: `--start_image` is a home image, and `1` and `2`
   jumping to it is intended. No code change (see success criterion 7).
4. Done 2026-12-01 with the image index cache: the `dir_path` default is
   `None` and is resolved inside `walk`.
5. Done 2026-12-01 with the image index cache: `walk` filters indexed
   relative paths by the mode prefix, so `--path` works with or without a
   trailing slash.
6. Decided 2026-12-01: PySide6, through `qtpy`. See Tech Stack.
7. Done 2026-12-01: `main_window.py` imports Qt through `qtpy` only.
8. Resolved 2026-10-17: `compress_images.py` is out of scope for this spec
   and gets its own co-located `SPEC-compress-images.md` (in tasks/todo.md).
9. Resolved 2026-12-01: `PySide2==5.15.2.1` has no wheel for Apple Silicon
   (only `macosx_10_13_intel` and `manylinux1_x86_64`), so the pinned
   requirements could not be installed on the owner's arm64 Mac. The
   requirements now pin PySide6 (question 6).
