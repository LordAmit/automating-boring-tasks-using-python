import json
import os
import shutil
import tempfile
from unittest import TestCase, mock

import image_index_cache as iic


def touch(path: str, content: bytes = b"x") -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as image_file:
        image_file.write(content)


def bump_mtime(folder: str) -> None:
    """Move a folder's modified time forward, so the test does not depend on
    the filesystem's timestamp resolution."""
    status = os.stat(folder)
    os.utime(folder, (status.st_atime, status.st_mtime + 10))


def drain(index: iic.ImageIndex, full: bool = False) -> list:
    """Run one refresh to its end, applying every message. Returns the
    message kinds in order."""
    messages = iic.start_refresh(index, full)
    kinds = []
    while not kinds or kinds[-1] not in ("done", "error"):
        kinds.append(index.apply(messages.get(timeout=10)))
    return kinds


class IndexTestCase(TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.root = os.path.join(self.base, "pictures")
        touch(os.path.join(self.root, "landscape", "a.jpg"))
        touch(os.path.join(self.root, "landscape", "b.png"), b"xxxx")
        touch(os.path.join(self.root, "portrait", "c.jpeg"))
        touch(os.path.join(self.root, "portrait", "deep", "d.bmp"))
        touch(os.path.join(self.root, "portrait", "notes.txt"))
        # Outside landscape/ and portrait/: never indexed.
        touch(os.path.join(self.root, "top.jpg"))
        touch(os.path.join(self.root, "other", "e.jpg"))
        touch(os.path.join(self.root, ".viewer_trash", "landscape", "f.jpg"))
        self._cache_dir = iic.cache_dir
        iic.cache_dir = os.path.join(self.base, "cache")
        iic._indexes.clear()

    def tearDown(self):
        iic.cache_dir = self._cache_dir
        iic._indexes.clear()
        shutil.rmtree(self.base)

    def reopen(self) -> iic.ImageIndex:
        """Load the index as a new process would."""
        iic._indexes.clear()
        return iic.get_index(self.root)


class TestBuildAndLoad(IndexTestCase):
    def test_first_call_lists_images_and_writes_the_cache_file(self):
        index = iic.get_index(self.root)

        self.assertEqual(
            sorted(index.images),
            ["landscape/a.jpg", "landscape/b.png", "portrait/c.jpeg",
             "portrait/deep/d.bmp"])
        self.assertEqual(
            sorted(index.folders),
            ["", "landscape", "portrait", "portrait/deep"])
        self.assertTrue(os.path.isfile(iic.cache_file_for(self.root)))
        self.assertEqual(index.missing_dates(), 4)

    def test_cache_file_is_outside_the_image_folder(self):
        cache_file = iic.cache_file_for(self.root)
        self.assertTrue(cache_file.startswith(iic.cache_dir + os.sep))
        self.assertEqual(cache_file, iic.cache_file_for(self.root + "/"))

    def test_second_process_loads_without_listing_any_folder(self):
        iic.get_index(self.root)
        with mock.patch.object(iic.os, "scandir",
                               side_effect=AssertionError("listed")):
            index = self.reopen()
        self.assertEqual(len(index.images), 4)

    def test_same_process_returns_the_same_object(self):
        self.assertIs(iic.get_index(self.root), iic.get_index(self.root + "/"))

    def test_unreadable_cache_file_is_rebuilt(self):
        iic.get_index(self.root)
        with open(iic.cache_file_for(self.root), "w") as cache_file:
            cache_file.write("{ not json")
        self.assertEqual(len(self.reopen().images), 4)

    def test_other_format_version_is_rebuilt(self):
        iic.get_index(self.root)
        with open(iic.cache_file_for(self.root), "w") as cache_file:
            json.dump({"version": 0, "folders": {}, "images": []}, cache_file)
        self.assertEqual(len(self.reopen().images), 4)

    def test_entries_filter_by_prefix_and_return_absolute_paths(self):
        index = iic.get_index(self.root + "/")
        paths = sorted(entry[0] for entry in index.entries("landscape/"))
        self.assertEqual(
            paths,
            [self.root + "/landscape/a.jpg", self.root + "/landscape/b.png"])


class TestRefresh(IndexTestCase):
    def test_refresh_reads_dates_and_sizes_and_saves_them(self):
        index = iic.get_index(self.root)
        kinds = drain(index)

        self.assertEqual(kinds, ["dates", "done"])
        self.assertEqual(index.missing_dates(), 0)
        b_path = os.path.join(self.root, "landscape", "b.png")
        self.assertEqual(index.images["landscape/b.png"],
                         (os.path.getmtime(b_path), 4))
        self.assertEqual(self.reopen().images["landscape/b.png"],
                         (os.path.getmtime(b_path), 4))

    def test_unchanged_tree_is_not_listed_and_no_file_is_read(self):
        index = iic.get_index(self.root)
        drain(index)
        with mock.patch.object(iic.os, "scandir",
                               side_effect=AssertionError("listed")), \
                mock.patch.object(iic, "read_dates",
                                  side_effect=AssertionError("read")):
            plan = iic.plan_refresh(self.root, index.folders, index.images)
        self.assertEqual(plan, (index.folders, index.images, []))
        self.assertEqual(drain(index), ["done"])

    def test_added_file_is_found_and_only_its_folder_is_listed(self):
        index = iic.get_index(self.root)
        drain(index)
        touch(os.path.join(self.root, "portrait", "new.jpg"))
        bump_mtime(os.path.join(self.root, "portrait"))

        listed = []
        real_scandir = os.scandir

        def recording_scandir(folder):
            listed.append(os.path.relpath(folder, self.root))
            return real_scandir(folder)

        with mock.patch.object(iic.os, "scandir", recording_scandir):
            _, images, to_read = iic.plan_refresh(
                self.root, index.folders, index.images)

        self.assertEqual(listed, ["portrait"])
        self.assertEqual(to_read, ["portrait/new.jpg"])
        self.assertEqual(images["portrait/c.jpeg"],
                         index.images["portrait/c.jpeg"])
        self.assertEqual(drain(index), ["structure", "dates", "done"])
        self.assertEqual(index.missing_dates(), 0)
        self.assertIn("portrait/new.jpg", self.reopen().images)

    def test_images_outside_the_two_folders_leave_an_older_index(self):
        index = iic.get_index(self.root)
        drain(index)
        index.images["top.jpg"] = (1.0, 1)
        index.images["other/e.jpg"] = (1.0, 1)
        index.folders["other"] = os.stat(
            os.path.join(self.root, "other")).st_mtime

        self.assertEqual(drain(index), ["structure", "done"])
        self.assertEqual(
            sorted(index.images),
            ["landscape/a.jpg", "landscape/b.png", "portrait/c.jpeg",
             "portrait/deep/d.bmp"])
        self.assertNotIn("other", index.folders)

    def test_root_without_the_two_folders_gives_an_empty_index(self):
        shutil.rmtree(os.path.join(self.root, "landscape"))
        shutil.rmtree(os.path.join(self.root, "portrait"))

        index = iic.get_index(self.root)

        self.assertEqual(index.images, {})
        self.assertEqual(sorted(index.folders), [""])

    def test_removed_file_and_removed_folder_leave_the_index(self):
        index = iic.get_index(self.root)
        drain(index)
        os.remove(os.path.join(self.root, "landscape", "a.jpg"))
        bump_mtime(os.path.join(self.root, "landscape"))
        shutil.rmtree(os.path.join(self.root, "portrait", "deep"))
        bump_mtime(os.path.join(self.root, "portrait"))

        self.assertEqual(drain(index), ["structure", "done"])
        self.assertEqual(sorted(index.images),
                         ["landscape/b.png", "portrait/c.jpeg"])
        self.assertNotIn("portrait/deep", index.folders)

    def test_new_subfolder_is_listed(self):
        index = iic.get_index(self.root)
        drain(index)
        touch(os.path.join(self.root, "landscape", "more", "e.jpg"))
        bump_mtime(os.path.join(self.root, "landscape"))

        drain(index)
        self.assertIn("landscape/more/e.jpg", index.images)
        self.assertIn("landscape/more", index.folders)

    def test_file_edited_in_place_keeps_old_date_until_full_rescan(self):
        index = iic.get_index(self.root)
        drain(index)
        a_path = os.path.join(self.root, "landscape", "a.jpg")
        old_entry = index.images["landscape/a.jpg"]
        os.utime(a_path, (old_entry[0] + 100, old_entry[0] + 100))

        drain(index)
        self.assertEqual(index.images["landscape/a.jpg"], old_entry)

        kinds = drain(index, full=True)
        self.assertEqual(kinds, ["dates", "done"])
        self.assertEqual(index.images["landscape/a.jpg"][0],
                         old_entry[0] + 100)

    def test_unreachable_root_changes_nothing(self):
        index = iic.get_index(self.root)
        drain(index)
        before = dict(index.images)
        os.rename(self.root, self.root + "-unmounted")

        self.assertIsNone(
            iic.plan_refresh(self.root, index.folders, index.images))
        self.assertEqual(drain(index, full=True), ["error"])
        self.assertEqual(index.images, before)
        os.rename(self.root + "-unmounted", self.root)
        self.assertEqual(self.reopen().images, before)

    def test_interrupted_date_read_resumes_on_the_next_refresh(self):
        index = iic.get_index(self.root)
        with mock.patch.object(iic, "DATE_CHUNK", 2):
            messages = iic.start_refresh(index)
            index.apply(messages.get(timeout=10))   # first chunk only
        self.assertEqual(index.missing_dates(), 2)

        reopened = self.reopen()
        self.assertEqual(reopened.missing_dates(), 2)
        drain(reopened)
        self.assertEqual(reopened.missing_dates(), 0)


class TestForget(IndexTestCase):
    def test_forget_removes_the_image_and_saves(self):
        index = iic.get_index(self.root)
        index.forget(os.path.join(self.root, "landscape", "a.jpg"))

        self.assertNotIn("landscape/a.jpg", index.images)
        self.assertNotIn("landscape/a.jpg", self.reopen().images)

    def test_image_forgotten_during_a_refresh_does_not_come_back(self):
        index = iic.get_index(self.root)
        drain(index)
        touch(os.path.join(self.root, "portrait", "new.jpg"))
        bump_mtime(os.path.join(self.root, "portrait"))

        messages = iic.start_refresh(index)
        structure = messages.get(timeout=10)
        self.assertEqual(structure[0], "structure")
        self.assertIn("landscape/a.jpg", structure[2])
        index.forget(os.path.join(self.root, "landscape", "a.jpg"))
        index.apply(structure)

        self.assertNotIn("landscape/a.jpg", index.images)
        self.assertIn("portrait/new.jpg", index.images)
