import os
import shutil
import sys
import tempfile
import time
from unittest import TestCase, mock

from qtpy.QtCore import QEvent, Qt
from qtpy.QtGui import QImage, QKeyEvent, QPixmap
from qtpy.QtWidgets import QApplication, QLabel

sys.argv = ["image_viewer", "--path", "/tmp"]

import argument_handler as argh
import image_index_cache as iic
import image_trash
import image_widget
from image_widget import ImageWidget


class TestImageWidget(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_scale_and_display_image_handles_pixmap_scaling(self):
        widget = ImageWidget.__new__(ImageWidget)
        widget._image_label = QLabel()
        widget._image_label.resize(200, 100)
        widget._original_pixmap = QPixmap(400, 200)

        widget._scale_and_display_image()

        pixmap = widget._image_label.pixmap()
        self.assertIsNotNone(pixmap)
        self.assertFalse(pixmap.isNull())


def save_image(path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    image = QImage(4, 2, QImage.Format_RGB32)
    image.fill(0)
    assert image.save(path)


def bump_mtime(folder: str) -> None:
    status = os.stat(folder)
    os.utime(folder, (status.st_atime, status.st_mtime + 10))


class TestImageWidgetIndex(TestCase):
    """ImageWidget against a temp folder, with the index in a temp cache."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.root = os.path.join(self.base, "pictures") + "/"
        self.images = [
            os.path.join(self.root, "landscape", "a.png"),
            os.path.join(self.root, "landscape", "b.png"),
            os.path.join(self.root, "portrait", "c.png"),
            os.path.join(self.root, "portrait", "d.png"),
        ]
        for image in self.images:
            save_image(image)
        self._cache_dir = iic.cache_dir
        iic.cache_dir = os.path.join(self.base, "cache")
        iic._indexes.clear()
        self._argv = sys.argv
        sys.argv = ["image_viewer", "--path", self.root]
        self._file_path = argh._file_path
        argh._file_path = None
        self.widgets = []

    def tearDown(self):
        for widget in self.widgets:
            self.finish_refresh(widget)
            widget.timer.stop()
        iic.cache_dir = self._cache_dir
        iic._indexes.clear()
        sys.argv = self._argv
        argh._file_path = self._file_path
        shutil.rmtree(self.base)

    def new_widget(self) -> ImageWidget:
        """Start the viewer as a new process would: no index in memory."""
        iic._indexes.clear()
        widget = ImageWidget()
        self.widgets.append(widget)
        return widget

    def finish_refresh(self, widget: ImageWidget) -> None:
        deadline = time.time() + 10
        while widget._refresh_queue is not None:
            self.assertLess(time.time(), deadline, "refresh did not finish")
            widget._drain_index_refresh()
            time.sleep(0.01)

    def press(self, widget: ImageWidget, key, text: str = "") -> None:
        widget.keyReleaseEvent(
            QKeyEvent(QEvent.KeyRelease, key, Qt.NoModifier, text))

    def index(self) -> iic.ImageIndex:
        return iic.get_index(self.root)

    def test_image_area_reaches_the_edges_of_the_window(self):
        widget = self.new_widget()
        widget.resize(400, 300)
        widget._layout.activate()

        self.assertEqual(widget._image_label.geometry(), widget.rect())

    def test_first_start_writes_the_index_and_reads_dates_after(self):
        widget = self.new_widget()

        self.assertEqual(sorted(widget._all_images), sorted(self.images))
        self.assertTrue(os.path.isfile(iic.cache_file_for(self.root)))
        self.finish_refresh(widget)
        self.assertEqual(self.index().missing_dates(), 0)

    def test_second_start_shows_images_without_listing_the_folder(self):
        self.finish_refresh(self.new_widget())
        iic._indexes.clear()
        with mock.patch.object(iic.os, "scandir",
                               side_effect=AssertionError("listed")):
            widget = ImageWidget()
            self.widgets.append(widget)
            self.assertEqual(sorted(widget._all_images), sorted(self.images))
            self.finish_refresh(widget)

    def test_image_added_between_runs_appears_after_the_refresh(self):
        self.finish_refresh(self.new_widget())
        added = os.path.join(self.root, "portrait", "e.png")
        save_image(added)
        bump_mtime(os.path.join(self.root, "portrait"))

        widget = self.new_widget()
        self.assertNotIn(added, widget._all_images)
        shown = widget.get_current_image_path_str()
        order = list(widget._all_images)

        self.finish_refresh(widget)
        self.assertEqual(widget._all_images, order + [added])
        self.assertEqual(widget.get_current_image_path_str(), shown)

    def test_image_removed_between_runs_leaves_after_the_refresh(self):
        self.finish_refresh(self.new_widget())
        os.remove(self.images[0])
        bump_mtime(os.path.join(self.root, "landscape"))

        widget = self.new_widget()
        self.finish_refresh(widget)
        self.assertEqual(sorted(widget._all_images), sorted(self.images[1:]))
        self.assertNotEqual(widget.get_current_image_path_str(),
                            self.images[0])

    def test_filter_keeps_new_images_of_the_other_folder_out(self):
        widget = self.new_widget()
        self.finish_refresh(widget)
        self.press(widget, Qt.Key_1, "1")
        added = os.path.join(self.root, "portrait", "e.png")
        save_image(added)
        bump_mtime(os.path.join(self.root, "portrait"))

        self.press(widget, Qt.Key_U, "u")
        self.finish_refresh(widget)
        self.assertEqual(sorted(widget._all_images), sorted(self.images[:2]))

    def test_u_rescans_and_refuses_a_second_scan_while_one_runs(self):
        widget = self.new_widget()
        self.finish_refresh(widget)
        added = os.path.join(self.root, "landscape", "e.png")
        save_image(added)

        self.press(widget, Qt.Key_U, "u")
        self.assertEqual(widget._delay_toast.text(), "rescanning")
        self.assertFalse(widget.start_index_refresh(full=True))
        self.finish_refresh(widget)

        self.assertIn(added, widget._all_images)
        self.assertEqual(widget._delay_toast.text(), "rescan done: 5 images")

    def test_delete_removes_the_image_from_the_index(self):
        widget = self.new_widget()
        self.finish_refresh(widget)
        target = widget.get_current_image_path_str()

        with mock.patch.object(image_trash, "send2trash", os.remove):
            widget.image_delete()

        self.assertNotIn(target, widget._all_images)
        iic._indexes.clear()
        paths = [entry[0] for entry in self.index().entries()]
        self.assertEqual(sorted(paths),
                         sorted(set(self.images) - {target}))

    def no_trash(self):
        """A volume without a Trash."""
        refuse = mock.Mock(side_effect=OSError("Directory not found"))
        return mock.patch.object(image_trash, "send2trash", refuse)

    def test_delete_without_a_trash_moves_the_image_to_the_holding_folder(
            self):
        widget = self.new_widget()
        self.finish_refresh(widget)
        target = widget.get_current_image_path_str()
        held = os.path.join(self.root, image_trash.HOLDING_FOLDER_NAME,
                            os.path.relpath(target, self.root))

        with self.no_trash():
            self.press(widget, Qt.Key_Delete)

        self.assertFalse(os.path.exists(target))
        self.assertTrue(os.path.isfile(held))
        self.assertNotIn(target, widget._all_images)
        self.assertNotEqual(widget.get_current_image_path_str(), target)
        self.assertEqual(widget._delay_toast.text(), "moved to .viewer_trash")
        iic._indexes.clear()
        paths = [entry[0] for entry in self.index().entries()]
        self.assertEqual(sorted(paths),
                         sorted(set(self.images) - {target}))

    def test_held_image_stays_out_of_the_list_after_a_rescan(self):
        widget = self.new_widget()
        self.finish_refresh(widget)
        target = widget.get_current_image_path_str()
        with self.no_trash():
            self.press(widget, Qt.Key_Delete)

        self.press(widget, Qt.Key_U, "u")
        self.finish_refresh(widget)

        self.assertEqual(sorted(widget._all_images),
                         sorted(set(self.images) - {target}))

    def test_delete_that_cannot_move_the_file_keeps_the_image(self):
        widget = self.new_widget()
        self.finish_refresh(widget)
        target = widget.get_current_image_path_str()

        with self.no_trash(), mock.patch.object(
                image_trash.os, "rename",
                side_effect=OSError("Permission denied")):
            self.press(widget, Qt.Key_Delete)

        self.assertTrue(os.path.isfile(target))
        self.assertIn(target, widget._all_images)
        self.assertEqual(widget.get_current_image_path_str(), target)
        self.assertIn("could not delete", widget._delay_toast.text())
        self.assertIn(target,
                      [entry[0] for entry in self.index().entries()])

    def test_image_that_is_gone_is_dropped_when_shown(self):
        widget = self.new_widget()
        self.finish_refresh(widget)
        gone_index = (widget._current_index + 1) % len(widget._all_images)
        gone = widget._all_images[gone_index]
        os.remove(gone)

        widget._set_image(gone_index)

        self.assertNotIn(gone, widget._all_images)
        self.assertEqual(len(widget._all_images), 3)
        self.assertFalse(widget._original_pixmap.isNull())
        self.assertNotIn(gone, [entry[0] for entry in self.index().entries()])

    def test_nothing_is_dropped_while_the_root_folder_is_unreachable(self):
        widget = self.new_widget()
        self.finish_refresh(widget)
        with mock.patch.object(image_widget.os.path, "isdir",
                               return_value=False), \
                mock.patch.object(image_widget.os.path, "exists",
                                  return_value=False):
            self.assertFalse(widget._drop_if_gone(self.images[0]))
        self.assertEqual(len(widget._all_images), 4)
        self.assertEqual(len(self.index().entries()), 4)

    def test_date_sort_before_dates_are_read_shows_how_many_are_left(self):
        widget = self.new_widget()
        with mock.patch.object(iic.ImageIndex, "missing_dates",
                               return_value=3):
            widget.sort_by_date()
        self.assertEqual(widget._delay_toast.text(),
                         "dates still loading: 3 left")
