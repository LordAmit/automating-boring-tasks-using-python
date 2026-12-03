import sys
from unittest import TestCase, mock

import argument_handler as argh


class TestMountUrl(TestCase):
    def setUp(self):
        self._argv = sys.argv
        patches = [mock.patch.object(argh, name, None) for name in
                   ("_file_path", "_ignore_keyword", "_backup_path",
                    "_start_image_path", "_mount_url")]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def tearDown(self):
        sys.argv = self._argv

    def test_mount_url_is_read_from_the_arguments(self):
        sys.argv = ["image_viewer", "--path", "/tmp",
                    "--mount_url", "smb://server/share"]
        self.assertEqual(argh.get_mount_url(), "smb://server/share")

    def test_mount_url_is_none_when_not_given(self):
        sys.argv = ["image_viewer", "--path", "/tmp"]
        self.assertIsNone(argh.get_mount_url())
