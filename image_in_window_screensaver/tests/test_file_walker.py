import os
import shutil
import sys
import tempfile
from unittest import TestCase, mock

sys.argv = ["image_viewer", "--path", "/tmp"]

import argument_handler as argh
import file_walker
import image_index_cache as iic


def touch(path: str, content: bytes = b"x") -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as image_file:
        image_file.write(content)


def read_all_dates(root: str) -> None:
    index = iic.get_index(root)
    messages = iic.start_refresh(index)
    while index.apply(messages.get(timeout=10)) not in ("done", "error"):
        pass


class TestWalk(TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.root = os.path.join(self.base, "pictures")
        self.old = os.path.join(self.root, "landscape", "old.jpg")
        self.new = os.path.join(self.root, "landscape", "new.png")
        self.tall = os.path.join(self.root, "portrait", "tall.jpeg")
        touch(self.old, b"x" * 30)
        touch(self.new, b"x" * 10)
        touch(self.tall, b"x" * 20)
        touch(os.path.join(self.root, "portrait", "notes.txt"))
        os.utime(self.old, (1000, 1000))
        os.utime(self.tall, (2000, 2000))
        os.utime(self.new, (3000, 3000))
        self._cache_dir = iic.cache_dir
        iic.cache_dir = os.path.join(self.base, "cache")
        iic._indexes.clear()
        self._ignore = argh._ignore_keyword
        sys.argv = ["image_viewer", "--path", "/tmp"]

    def tearDown(self):
        iic.cache_dir = self._cache_dir
        iic._indexes.clear()
        argh._ignore_keyword = self._ignore
        shutil.rmtree(self.base)

    def test_returns_every_image_as_an_absolute_path(self):
        images = file_walker.walk(dir_path=self.root + "/")
        self.assertEqual(sorted(images), sorted([self.old, self.new, self.tall]))

    def test_mode_filters_to_one_folder(self):
        self.assertEqual(
            sorted(file_walker.walk("landscape/", dir_path=self.root + "/")),
            sorted([self.old, self.new]))
        self.assertEqual(
            file_walker.walk("portrait/", dir_path=self.root + "/"),
            [self.tall])
        self.assertEqual(file_walker.get_mode(), "portrait/")

    def test_mode_works_when_the_path_has_no_trailing_slash(self):
        self.assertEqual(
            file_walker.walk("portrait/", dir_path=self.root), [self.tall])

    def test_default_path_comes_from_the_arguments_at_call_time(self):
        sys.argv = ["image_viewer", "--path", self.root]
        with mock.patch.object(argh, "_file_path", None):
            self.assertEqual(len(file_walker.walk()), 3)

    def test_second_walk_does_not_list_the_folder(self):
        file_walker.walk(dir_path=self.root)
        with mock.patch.object(iic.os, "scandir",
                               side_effect=AssertionError("listed")):
            self.assertEqual(len(file_walker.walk(dir_path=self.root)), 3)
            self.assertEqual(
                len(file_walker.walk("landscape/", dir_path=self.root)), 2)

    def test_sort_by_date_uses_recorded_dates_without_reading_files(self):
        read_all_dates(self.root)
        with mock.patch.object(file_walker.os.path, "getmtime",
                               side_effect=AssertionError("read")):
            self.assertEqual(
                file_walker.walk(is_sorted=True, dir_path=self.root),
                [self.old, self.tall, self.new])
            self.assertEqual(
                file_walker.walk(is_sorted=True, reverse_sort=True,
                                 dir_path=self.root),
                [self.new, self.tall, self.old])

    def test_sort_by_size_puts_the_biggest_first(self):
        read_all_dates(self.root)
        self.assertEqual(
            file_walker.walk(increasing_size_sort=True, dir_path=self.root),
            [self.old, self.tall, self.new])

    def test_sort_before_dates_are_read_does_not_fail(self):
        images = file_walker.walk(is_sorted=True, dir_path=self.root)
        self.assertEqual(len(images), 3)

    def test_ignore_words_are_applied_to_the_indexed_list(self):
        # the words match anywhere in the full path, so they are file names
        argh._ignore_keyword = "old.jpg,tall.jpeg"
        self.assertEqual(file_walker.walk(dir_path=self.root), [self.new])

    def test_folder_that_cannot_be_reached_does_not_end_the_program(self):
        missing = os.path.join(self.base, "not_mounted")
        self.assertEqual(file_walker.walk(dir_path=missing), [])
