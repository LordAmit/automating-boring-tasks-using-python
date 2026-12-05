"""Recoverable delete for user images. No Qt.

An image goes to the system Trash. A volume without a Trash (most network
shares) makes that fail; the image is then moved to a holding folder inside
the viewer's root folder, next to landscape/ and portrait/, under the same
relative path, so it can be put back by hand. Nothing here removes a file
for good.
"""
import os

from send2trash import send2trash

import custom_log as l

# Name of the holding folder. image_index_cache scans only landscape/ and
# portrait/, so held images never come back into the viewer's list.
HOLDING_FOLDER_NAME = ".viewer_trash"

SYSTEM_TRASH = "Trash"


def move_to_trash(image_path: str, root: str) -> str:
    """Move image_path to the system Trash, or to the holding folder in root
    when the Trash refuses it. root is the viewer's --path folder.

    Returns SYSTEM_TRASH, or the new path of the file in the holding folder.
    Raises OSError when the file could be moved to neither."""
    try:
        send2trash(image_path)
        return SYSTEM_TRASH
    except OSError as error:
        l.log("system Trash refused {}: {}".format(image_path, error))
    return _move_to_holding_folder(image_path, root)


def _move_to_holding_folder(image_path: str, root: str) -> str:
    image_path = os.path.abspath(image_path)
    root = os.path.abspath(root)
    destination = _free_path(os.path.join(
        root, HOLDING_FOLDER_NAME, os.path.relpath(image_path, root)))
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    # os.rename stays on one volume, so it never copies and never leaves
    # the image in two places.
    os.rename(image_path, destination)
    l.log("moved to holding folder: " + destination)
    return destination


def _free_path(path: str) -> str:
    """path, or path with " (1)", " (2)", ... before the extension when a
    file of that name is already held."""
    if not os.path.exists(path):
        return path
    stem, extension = os.path.splitext(path)
    count = 1
    while os.path.exists("{} ({}){}".format(stem, count, extension)):
        count += 1
    return "{} ({}){}".format(stem, count, extension)
