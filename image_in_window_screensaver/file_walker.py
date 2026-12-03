from logging import currentframe
from os import path
from typing import List
import custom_log as c_log
import os
import argument_handler as argh
import image_index_cache

current_mode = None


def get_mode():
    return current_mode


def walk(mode=None, is_sorted: bool = False,
         reverse_sort: bool = False, dir_path: str = None,
         increasing_size_sort: bool = False) -> List:
    """
    returns list of absolute path of images with png, bmp or jpg extensions
    under a path. The list comes from the on-disk index kept by
    image_index_cache, so the folder itself is listed only on the first run.
    :param increasing_size_sort:
    :param reverse_sort: allows sorting in reverse
    :param is_sorted: can sort based on time-date
    :param mode: can be landscape or portrait
    :param dir_path: to the directory where images will be searched for, defaults
    to argument
    :return: List of string path of images
    """
    global current_mode
    current_mode = mode
    if dir_path is None:
        dir_path = argh.get_path()
    c_log.log(dir_path)
    ignore: str = argh.get_ignore_word()
    # A folder that cannot be reached (share not mounted) is not an error
    # here: the list then comes from the saved index. main_window checks the
    # folder at start and offers to mount it.
    if not path.exists(dir_path):
        c_log.log("path does not exist, using the saved index")
    prefix = mode.strip("/") + "/" if mode else ""
    entries = image_index_cache.get_index(dir_path).entries(prefix)
    if ignore:
        entries = [entry for entry in entries
                   if not is_exclude_image(entry[0], ignore)]
    # A file whose date or size has not been read yet sorts as 0.
    if is_sorted:
        entries.sort(key=lambda entry: entry[1] or 0)
    if reverse_sort:
        entries.sort(key=lambda entry: entry[1] or 0, reverse=True)
    if increasing_size_sort:
        entries.sort(key=lambda entry: entry[2] or 0, reverse=True)
    return [entry[0] for entry in entries]


def is_exclude_image(image_path: str, ignore_word: str) -> bool:
    import custom_log as l
    l.log(ignore_word)
    # exit()
    if ',' in ignore_word:
        list_ignores = ignore_word.split(',')

        for word in list_ignores:
            if image_path.lower().find(word) != -1:
                l.log(["found entry in list_ignore: ", image_path, word])
                return True
    else:
        if image_path.lower().find(ignore_word) != -1:
            l.log(["found entry in list_ignore: ", image_path, ignore_word])
            return True
    return False
