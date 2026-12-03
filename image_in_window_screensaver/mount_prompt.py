"""Start-up dialog for an image folder that cannot be reached.

Shows which folder is missing and offers to mount the share given by
--mount_url. The mount itself is done by share_mounter.
"""
from typing import Optional, Tuple

from qtpy.QtCore import Qt
from qtpy.QtWidgets import (QAbstractButton, QApplication, QMessageBox,
                            QProgressDialog)

import custom_log as l
import share_mounter

TITLE = "Amit's Image Viewer"


def build_dialog(path: str, mount_url: Optional[str],
                 reason: Optional[str] = None
                 ) -> Tuple[QMessageBox, Optional[QAbstractButton]]:
    """The dialog and its mount button. The button is None when there is no
    mount_url; the dialog then has Quit only. reason is the result of an
    earlier mount attempt; with it the mount button reads Retry."""
    box = QMessageBox()
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle(TITLE)
    box.setText("The image folder cannot be reached.")
    lines = [path]
    if reason:
        lines.append("Mount attempt: {}.".format(reason))
    if mount_url:
        lines.append("Mount {} now?".format(mount_url))
    else:
        lines.append("No share address is known. Mount the share yourself, "
                     "or start the viewer with --mount_url.")
    box.setInformativeText("\n\n".join(lines))
    mount_button = None
    if mount_url:
        mount_button = box.addButton("Retry" if reason else "Mount",
                                     QMessageBox.AcceptRole)
        box.setDefaultButton(mount_button)
    box.addButton("Quit", QMessageBox.RejectRole)
    return box, mount_button


def _ask(path: str, mount_url: Optional[str], reason: Optional[str]) -> bool:
    """Show the dialog. True when the user chose to mount."""
    box, mount_button = build_dialog(path, mount_url, reason)
    box.exec()
    return mount_button is not None and box.clickedButton() is mount_button


def _mount(mount_url: str, path: str) -> Optional[str]:
    """Mount with a busy window on screen. Returns None or the reason the
    folder is still missing."""
    busy = QProgressDialog("Mounting {} ...".format(mount_url), None, 0, 0)
    busy.setWindowTitle(TITLE)
    busy.setWindowModality(Qt.ApplicationModal)
    busy.setMinimumDuration(0)
    busy.show()
    try:
        return share_mounter.mount_and_wait(
            mount_url, path, tick=QApplication.processEvents)
    finally:
        busy.close()


def ensure_reachable(path: str, mount_url: Optional[str]) -> bool:
    """True when path is a folder, mounting the share first if the user
    agrees. False when the user chose Quit. Needs a QApplication."""
    reason = None
    while not share_mounter.is_reachable(path):
        l.log("cannot reach " + path)
        if not _ask(path, mount_url, reason):
            return False
        # The share may have come up while the dialog was open.
        if share_mounter.is_reachable(path):
            break
        reason = _mount(mount_url, path)
    return True
