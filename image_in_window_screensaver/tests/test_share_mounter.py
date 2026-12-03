import os
import shutil
import tempfile
from unittest import TestCase, mock

import share_mounter


class FakeProcess:
    """Stands in for the osascript process."""

    def __init__(self, exit_code=None, error_text="", on_poll=None):
        self.exit_code = exit_code
        self.stderr = mock.Mock()
        self.stderr.read.return_value = error_text
        self.on_poll = on_poll

    def poll(self):
        if self.on_poll:
            self.on_poll()
        return self.exit_code


class TestShareMounter(TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.folder = os.path.join(self.base, "share", "x")

    def tearDown(self):
        shutil.rmtree(self.base)

    def mount(self, process, **kwargs):
        with mock.patch.object(share_mounter, "start_mount",
                               return_value=process) as start:
            result = share_mounter.mount_and_wait(
                "smb://server/share", self.folder, interval_secs=0.01,
                **kwargs)
        start.assert_called_once_with("smb://server/share")
        return result

    def test_is_reachable_is_true_only_for_a_folder(self):
        self.assertFalse(share_mounter.is_reachable(self.folder))
        os.makedirs(self.folder)
        self.assertTrue(share_mounter.is_reachable(self.folder))
        a_file = os.path.join(self.base, "file")
        open(a_file, "w").close()
        self.assertFalse(share_mounter.is_reachable(a_file))

    def test_mount_script_quotes_the_address(self):
        self.assertEqual(share_mounter.mount_script("smb://server/share"),
                         'mount volume "smb://server/share"')
        self.assertEqual(share_mounter.mount_script('a"b\\c'),
                         'mount volume "a\\"b\\\\c"')

    def test_start_mount_runs_osascript_with_the_script(self):
        with mock.patch.object(share_mounter.subprocess, "Popen") as popen:
            share_mounter.start_mount("smb://server/share")
        self.assertEqual(
            popen.call_args.args[0],
            ["/usr/bin/osascript", "-e", 'mount volume "smb://server/share"'])

    def test_returns_none_when_the_folder_appears(self):
        polls = []

        def appear_on_third_poll():
            polls.append(1)
            if len(polls) == 3:
                os.makedirs(self.folder)

        process = FakeProcess(on_poll=appear_on_third_poll)
        self.assertIsNone(self.mount(process, timeout_secs=5))

    def test_folder_that_appears_as_the_command_ends_counts(self):
        process = FakeProcess(exit_code=0,
                              on_poll=lambda: os.makedirs(self.folder,
                                                          exist_ok=True))
        self.assertIsNone(self.mount(process, timeout_secs=5))

    def test_failed_mount_returns_the_error_text(self):
        process = FakeProcess(exit_code=1, error_text="server not found\n")
        self.assertEqual(self.mount(process, timeout_secs=5),
                         "the mount failed: server not found")

    def test_failed_mount_without_text_returns_the_exit_code(self):
        process = FakeProcess(exit_code=3)
        self.assertEqual(self.mount(process, timeout_secs=5),
                         "the mount failed: exit code 3")

    def test_mounted_share_without_the_folder_is_reported(self):
        process = FakeProcess(exit_code=0)
        self.assertEqual(self.mount(process, timeout_secs=5),
                         "the share is mounted, but this folder is not on it")

    def test_timeout_is_reported_and_tick_is_called(self):
        ticks = []
        process = FakeProcess()
        result = self.mount(process, timeout_secs=0.05,
                            tick=lambda: ticks.append(1))
        self.assertEqual(result,
                         "the folder did not appear within 0.05 seconds")
        self.assertTrue(ticks)

    def test_mount_command_that_cannot_start_is_reported(self):
        with mock.patch.object(share_mounter, "start_mount",
                               side_effect=OSError("no osascript")):
            result = share_mounter.mount_and_wait("smb://server/share",
                                                  self.folder)
        self.assertEqual(result, "could not start the mount: no osascript")
