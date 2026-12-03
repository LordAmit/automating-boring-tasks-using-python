import os
import shutil
import tempfile
from unittest import TestCase, mock

from qtpy.QtWidgets import QApplication

import mount_prompt

URL = "smb://server/share"


def button_texts(box):
    return [button.text() for button in box.buttons()]


class TestMountPrompt(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.folder = os.path.join(self.base, "share", "x")

    def tearDown(self):
        shutil.rmtree(self.base)

    def test_dialog_names_the_folder_and_offers_mount_and_quit(self):
        box, mount_button = mount_prompt.build_dialog(self.folder, URL)
        self.assertEqual(box.text(), "The image folder cannot be reached.")
        self.assertIn(self.folder, box.informativeText())
        self.assertIn("Mount {} now?".format(URL), box.informativeText())
        self.assertEqual(mount_button.text(), "Mount")
        self.assertEqual(sorted(button_texts(box)), ["Mount", "Quit"])

    def test_dialog_after_a_failed_mount_shows_the_reason_and_retry(self):
        box, mount_button = mount_prompt.build_dialog(
            self.folder, URL, "the mount failed: server not found")
        self.assertIn("the mount failed: server not found",
                      box.informativeText())
        self.assertEqual(mount_button.text(), "Retry")
        self.assertEqual(sorted(button_texts(box)), ["Quit", "Retry"])

    def test_dialog_without_an_address_has_quit_only(self):
        box, mount_button = mount_prompt.build_dialog(self.folder, None)
        self.assertIsNone(mount_button)
        self.assertEqual(button_texts(box), ["Quit"])
        self.assertIn("--mount_url", box.informativeText())

    def test_reachable_folder_shows_no_dialog(self):
        os.makedirs(self.folder)
        with mock.patch.object(mount_prompt, "_ask",
                               side_effect=AssertionError("asked")):
            self.assertTrue(mount_prompt.ensure_reachable(self.folder, URL))

    def test_quit_returns_false_and_mounts_nothing(self):
        with mock.patch.object(mount_prompt, "_ask", return_value=False), \
                mock.patch.object(mount_prompt, "_mount",
                                  side_effect=AssertionError("mounted")):
            self.assertFalse(mount_prompt.ensure_reachable(self.folder, URL))

    def test_mount_that_works_returns_true(self):
        def mount(url, path):
            os.makedirs(path)
            return None

        with mock.patch.object(mount_prompt, "_ask",
                               return_value=True) as ask, \
                mock.patch.object(mount_prompt, "_mount",
                                  side_effect=mount) as mounted:
            self.assertTrue(mount_prompt.ensure_reachable(self.folder, URL))
        ask.assert_called_once_with(self.folder, URL, None)
        mounted.assert_called_once_with(URL, self.folder)

    def test_failed_mount_asks_again_with_the_reason(self):
        with mock.patch.object(mount_prompt, "_ask",
                               side_effect=[True, False]) as ask, \
                mock.patch.object(mount_prompt, "_mount",
                                  return_value="the mount failed: x"):
            self.assertFalse(mount_prompt.ensure_reachable(self.folder, URL))
        self.assertEqual(ask.call_args_list,
                         [mock.call(self.folder, URL, None),
                          mock.call(self.folder, URL, "the mount failed: x")])

    def test_folder_that_came_up_while_the_dialog_was_open_is_not_mounted(self):
        def ask(path, url, reason):
            os.makedirs(path)
            return True

        with mock.patch.object(mount_prompt, "_ask", side_effect=ask), \
                mock.patch.object(mount_prompt, "_mount",
                                  side_effect=AssertionError("mounted")):
            self.assertTrue(mount_prompt.ensure_reachable(self.folder, URL))

    def test_mount_shows_a_busy_window_and_passes_the_result_on(self):
        with mock.patch.object(mount_prompt.share_mounter, "mount_and_wait",
                               return_value="the mount failed: x") as wait:
            self.assertEqual(mount_prompt._mount(URL, self.folder),
                             "the mount failed: x")
        self.assertEqual(wait.call_args.args, (URL, self.folder))
        self.assertIs(wait.call_args.kwargs["tick"],
                      QApplication.processEvents)
