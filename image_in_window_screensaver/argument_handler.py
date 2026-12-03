import argparse
import custom_log as l

_file_path: str = None
_ignore_keyword: str = None
_backup_path: str = None
_start_image_path: str = None
_mount_url: str = None

def get_path() -> str:
    global _file_path
    if _file_path:
        return _file_path
    else:
        _get_arguments()
        return _file_path


def get_ignore_word() -> str:
    global _ignore_keyword
    if _ignore_keyword:
        return _ignore_keyword
    else:
        _get_arguments()
        return _ignore_keyword


def get_backup()->str:
    global _backup_path
    if not _backup_path:
        _get_arguments()
    return _backup_path

def get_start_image_path()->str:
    global _start_image_path
    if not _start_image_path:
        _get_arguments()
    return _start_image_path

def get_mount_url()->str:
    global _mount_url
    if not _mount_url:
        _get_arguments()
    return _mount_url

def _get_arguments():
    l.log("parsing arguments")
    global _file_path
    global _ignore_keyword
    global _backup_path
    global _start_image_path
    global _mount_url

    parser = argparse.ArgumentParser()
    parser.add_argument('--ignore', type=str, help='keywords to be ignored while parsing files')
    parser.add_argument('--path', type=str, help='address from where images will be pursed', required=True)
    parser.add_argument('--backup', type=str, help='directory path for backing up non-compressed images')
    parser.add_argument('--start_image', type=str, help='start image path')
    parser.add_argument('--mount_url', type=str, help='address of the network share that holds --path, for example smb://server/share; offered for mounting when --path cannot be reached')
    args = parser.parse_args()
    _file_path = args.path
    _backup_path = args.backup
    _mount_url = args.mount_url
    if args.start_image:
        _start_image_path = args.start_image
    if args.ignore:
        _ignore_keyword = args.ignore
