# Todo: image_in_window_screensaver

Spec: ../SPEC.md (status: draft, awaiting approval)

## Decided, not yet implemented

- [x] Task: `file_walker.walk` default `dir_path=None`, resolve `argh.get_path()` inside the function (spec Q4)
  - Acceptance: importing `file_walker` no longer parses argv; tests do not need to patch `sys.argv` before import
  - Verify: test command in SPEC.md exits 0
  - Done 2026-12-01 with the image index cache. `walk` still reads `--ignore` through `argh` when called, so tests set `sys.argv` before calling it.
  - Files: file_walker.py, tests/test_file_walker.py
- [x] Task: build the mode path with `os.path.join` in `walk` (spec Q5)
  - Acceptance: `--path ~/Pictures/x` (no trailing slash) works with `1` and `2`
  - Verify: run viewer with and without trailing slash, press `1`
  - Done 2026-12-01 with the image index cache (mode is a prefix filter on indexed paths). Covered by `tests/test_file_walker.py`; viewer run pending.
  - Files: file_walker.py
- [x] Task: drop direct `PySide2` imports from `main_window.py` (spec Q7)
  - Acceptance: only `qtpy` imports remain; app starts
  - Verify: run viewer
  - Done 2026-12-01. Started headless under PySide6 6.12 on a local demo folder and stayed up.
  - Files: main_window.py
- [ ] Task: write co-located `SPEC-compress-images.md` for `compress_images.py` (spec Q8)
  - Acceptance: spec covers objective, commands, ImageMagick dependency, boundaries
  - Verify: review
  - Files: SPEC-compress-images.md

## To decide

- [x] Decide: stay on PySide2 with Python 3.11, or migrate to PySide6 (spec Q6)
  - Acceptance: decision recorded in SPEC.md Tech Stack
  - Decided 2026-12-01: PySide6 through qtpy. requirements.txt updated; 37 tests pass in `.venv`; viewer started headless on a local demo folder. A run with a visible window is pending.
  - Files: SPEC.md, requirements.txt

## Features

- [x] Task: `?` shows the keymap overlay, `Esc` hides it (SPEC.md "Feature: keymap overlay")
  - Acceptance: see spec section criteria 1 to 4
  - Verify: run viewer, press `?` in windowed and fullscreen mode, press `Esc`; manual check pending
  - Files: image_widget.py, readme.md
- [x] Task: delay toast on `=`, `-`, `+`, `_`, `t`, `y`, and play state on `p` (SPEC.md "Feature: delay toast")
  - Acceptance: see spec section criteria 1 to 4
  - Verify: run viewer, tap `=` five times fast, confirm one toast, hidden 2 s after last tap; manual check pending
  - Files: image_widget.py, readme.md
- [x] Task: image index cache (SPEC.md "Feature: image index cache")
  - Acceptance: see spec section criteria 1 to 10
  - Verify: test command in SPEC.md; 37 tests pass in `.venv` (PySide6 6.12 + qtpy 2.4.3)
  - Manual check pending: run the viewer on the NAS folder, close it, start it again and confirm the window opens at once; press `1`, `2`, `3`, `e`, `d`, `u`
  - Files: image_index_cache.py, file_walker.py, image_widget.py, readme.md, tests/
- [x] Task: mount prompt at start when `--path` cannot be reached (SPEC.md "Feature: mount prompt")
  - Acceptance: see spec section criteria 1 to 7
  - Verify: test command in SPEC.md; 60 tests pass in `.venv` on 2026-12-02. The real mount command returned its error text for a host that does not exist.
  - Manual check done 2026-12-02 by the owner: started the viewer with the share not mounted, pressed `Mount`, the viewer opened on the start image
  - Files: mount_prompt.py, share_mounter.py, main_window.py, argument_handler.py, file_walker.py, runme.sh, readme.md, tests/
- [x] Task: `Delete` on a volume without a Trash moves the image to a holding folder (SPEC.md "Feature: holding folder for deleted images")
  - Acceptance: see spec section criteria 1 to 6
  - Verify: test command in SPEC.md; 70 tests pass in `.venv` on 2026-12-04. `image_trash.move_to_trash` moved a scratch text file on the owner's share from `x/landscape/` to `x/.viewer_trash/landscape/`; the scratch file and the folder were removed afterwards.
  - Manual check pending: run the viewer on the share, press `fn+delete` on an image, confirm the toast and the file under `/Volumes/personal_folder/x/.viewer_trash/`
  - Files: image_trash.py, image_widget.py, readme.md, tests/
- [x] Task: the index scans only `landscape/` and `portrait/` of the root (SPEC.md "Feature: image index cache", change of 2026-12-04)
  - Acceptance: the root's own files and its other folders are never listed; an older index loses such entries on the next refresh
  - Verify: test command in SPEC.md; 70 tests pass in `.venv` on 2026-12-04
  - Files: image_index_cache.py, tests/test_image_index_cache.py

## To measure

- [ ] Measure: can dates be read in bulk from the share (for example a long-format listing) faster than one request per file? One request per file took 196 s for 14,394 files. Stopped on 2026-12-01 because a large copy to the NAS was running.
