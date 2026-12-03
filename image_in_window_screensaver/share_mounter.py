"""Mounts a network share on macOS and waits for a folder on it to appear.

No Qt in this module. The dialog that asks the user is in mount_prompt.
"""
import os
import subprocess
import time
from typing import Callable, Optional

import custom_log as l

MOUNT_TIMEOUT_SECS = 30
OSASCRIPT = "/usr/bin/osascript"


def is_reachable(path: str) -> bool:
    return os.path.isdir(path)


def mount_script(url: str) -> str:
    """The AppleScript line that mounts url, with the url quoted."""
    quoted = url.replace("\\", "\\\\").replace('"', '\\"')
    return 'mount volume "{}"'.format(quoted)


def start_mount(url: str) -> subprocess.Popen:
    """Start the macOS mount of url. macOS shows its own login window when
    the share needs a password that is not in the keychain."""
    l.log("mounting " + url)
    return subprocess.Popen([OSASCRIPT, "-e", mount_script(url)],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, text=True)


def mount_and_wait(url: str, path: str,
                   timeout_secs: float = MOUNT_TIMEOUT_SECS,
                   tick: Optional[Callable[[], None]] = None,
                   interval_secs: float = 0.1) -> Optional[str]:
    """Mount url and wait until path is a folder.

    Returns None when path can be reached, otherwise the reason as text.
    tick is called on every pass of the wait, so a caller with a window can
    keep it drawn. After the timeout the mount is left running, because the
    user may still be typing a password; a later is_reachable() sees the
    result.
    """
    try:
        process = start_mount(url)
    except OSError as error:
        return "could not start the mount: {}".format(error)

    deadline = time.monotonic() + timeout_secs
    while time.monotonic() < deadline:
        if is_reachable(path):
            return None
        exit_code = process.poll()
        if exit_code is not None:
            # The mount command ended; look once more before reporting.
            if is_reachable(path):
                return None
            if exit_code != 0:
                detail = (process.stderr.read() if process.stderr else "").strip()
                return "the mount failed: {}".format(
                    detail or "exit code {}".format(exit_code))
            return "the share is mounted, but this folder is not on it"
        if tick:
            tick()
        time.sleep(interval_secs)
    return "the folder did not appear within {:g} seconds".format(timeout_secs)
