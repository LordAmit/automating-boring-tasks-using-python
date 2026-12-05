import os
import shutil
import sys
import tempfile
from unittest import TestCase, mock

sys.argv = ["image_viewer", "--path", "/tmp"]

import image_trash


def touch(path: str, text: str = "x") -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


class TestImageTrash(TestCase):
    """move_to_trash on a temp folder that stands in for --path."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.image = os.path.join(self.root, "landscape", "a.png")
        touch(self.image, "first")
        self.held = os.path.join(self.root, image_trash.HOLDING_FOLDER_NAME,
                                 "landscape", "a.png")
        self.addCleanup(shutil.rmtree, self.root)

    def refuse(self):
        return mock.patch.object(
            image_trash, "send2trash",
            mock.Mock(side_effect=OSError("Directory not found")))

    def test_system_trash_is_used_when_it_accepts_the_file(self):
        with mock.patch.object(image_trash, "send2trash", os.remove):
            result = image_trash.move_to_trash(self.image, self.root)

        self.assertEqual(result, image_trash.SYSTEM_TRASH)
        self.assertFalse(os.path.exists(self.held))

    def test_refused_file_is_held_under_its_path_from_the_root(self):
        with self.refuse():
            result = image_trash.move_to_trash(self.image, self.root)

        self.assertEqual(result, self.held)
        self.assertFalse(os.path.exists(self.image))
        with open(self.held) as handle:
            self.assertEqual(handle.read(), "first")

    def test_a_second_file_of_the_same_name_does_not_replace_the_first(self):
        with self.refuse():
            image_trash.move_to_trash(self.image, self.root)
            touch(self.image, "second")
            result = image_trash.move_to_trash(self.image, self.root)

        numbered = self.held.replace("a.png", "a (1).png")
        self.assertEqual(result, numbered)
        with open(self.held) as handle:
            self.assertEqual(handle.read(), "first")
        with open(numbered) as handle:
            self.assertEqual(handle.read(), "second")

    def test_failed_move_raises_and_leaves_the_file(self):
        with self.refuse(), mock.patch.object(
                image_trash.os, "rename",
                side_effect=OSError("Permission denied")):
            with self.assertRaises(OSError):
                image_trash.move_to_trash(self.image, self.root)

        self.assertTrue(os.path.isfile(self.image))

    def test_root_with_a_trailing_slash_gives_the_same_holding_path(self):
        with self.refuse():
            result = image_trash.move_to_trash(self.image, self.root + "/")

        self.assertEqual(result, self.held)
