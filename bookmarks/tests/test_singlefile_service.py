import os
import subprocess
import tempfile
from unittest import mock

from django.test import TestCase, override_settings

from bookmarks.services import singlefile


class SingleFileServiceTestCase(TestCase):
    def setUp(self):
        self.temp_html_filepath = None

    def tearDown(self):
        if self.temp_html_filepath and os.path.exists(self.temp_html_filepath):
            os.remove(self.temp_html_filepath)

    def create_test_file(self, *args, **kwargs):
        descriptor, self.temp_html_filepath = tempfile.mkstemp(suffix=".tmp")
        os.close(descriptor)

    def complete_capture(self, *args, **kwargs):
        with open(self.temp_html_filepath, "w") as output:
            output.write("new capture")
        return 0

    def test_create_snapshot_failure(self):
        # subprocess fails - which it probably doesn't as single-file doesn't return exit codes
        with mock.patch("subprocess.Popen") as mock_popen:
            mock_popen.side_effect = subprocess.CalledProcessError(1, "command")

            with self.assertRaises(singlefile.SingleFileError):
                singlefile.create_snapshot("http://example.com", "nonexistentfile.tmp")

        # so also check that it raises error if output file isn't created
        with (
            mock.patch("subprocess.Popen"),
            self.assertRaises(singlefile.SingleFileError),
        ):
            singlefile.create_snapshot("http://example.com", "nonexistentfile.tmp")

    def test_create_snapshot_empty_options(self):
        mock_process = mock.Mock()
        mock_process.returncode = 0
        mock_process.wait.side_effect = self.complete_capture
        self.create_test_file()

        with mock.patch("subprocess.Popen", return_value=mock_process) as mock_popen:
            singlefile.create_snapshot("http://example.com", self.temp_html_filepath)

            expected_args = [
                "single-file",
                '--browser-arg="--headless=new"',
                '--browser-arg="--user-data-dir=./chromium-profile"',
                '--browser-arg="--no-sandbox"',
                '--browser-arg="--load-extension=uBOLite.chromium.mv3"',
                "http://example.com",
                self.temp_html_filepath,
            ]
            mock_popen.assert_called_with(expected_args, start_new_session=True)

    @override_settings(
        LD_SINGLEFILE_OPTIONS='--some-option "some value" --another-option "another value" --third-option="third value"'
    )
    def test_create_snapshot_custom_options(self):
        mock_process = mock.Mock()
        mock_process.returncode = 0
        mock_process.wait.side_effect = self.complete_capture
        self.create_test_file()

        with mock.patch("subprocess.Popen", return_value=mock_process) as mock_popen:
            singlefile.create_snapshot("http://example.com", self.temp_html_filepath)

            expected_args = [
                "single-file",
                '--browser-arg="--headless=new"',
                '--browser-arg="--user-data-dir=./chromium-profile"',
                '--browser-arg="--no-sandbox"',
                '--browser-arg="--load-extension=uBOLite.chromium.mv3"',
                "--some-option",
                "some value",
                "--another-option",
                "another value",
                "--third-option=third value",
                "http://example.com",
                self.temp_html_filepath,
            ]
            mock_popen.assert_called_with(expected_args, start_new_session=True)

    def test_create_snapshot_default_timeout_setting(self):
        mock_process = mock.Mock()
        mock_process.returncode = 0
        mock_process.wait.side_effect = self.complete_capture
        self.create_test_file()

        with mock.patch("subprocess.Popen", return_value=mock_process):
            singlefile.create_snapshot("http://example.com", self.temp_html_filepath)

            mock_process.wait.assert_called_with(timeout=120)

    @override_settings(LD_SINGLEFILE_TIMEOUT_SEC=180)
    def test_create_snapshot_custom_timeout_setting(self):
        mock_process = mock.Mock()
        mock_process.returncode = 0
        mock_process.wait.side_effect = self.complete_capture
        self.create_test_file()

        with mock.patch("subprocess.Popen", return_value=mock_process):
            singlefile.create_snapshot("http://example.com", self.temp_html_filepath)

            mock_process.wait.assert_called_with(timeout=180)


    def test_stale_output_is_not_accepted_after_failed_capture(self):
        self.create_test_file()
        for code in (0, 9):
            with open(self.temp_html_filepath, "w") as output:
                output.write("previous interrupted capture")
            process = mock.Mock(returncode=code)
            process.wait.return_value = code
            with mock.patch("subprocess.Popen", return_value=process):
                with self.assertRaises(singlefile.SingleFileError):
                    singlefile.create_snapshot("http://example.com", self.temp_html_filepath)

    def test_nonzero_exit_with_new_output_is_rejected(self):
        self.create_test_file()
        process = mock.Mock(returncode=9)
        process.wait.side_effect = self.complete_capture
        with mock.patch("subprocess.Popen", return_value=process):
            with self.assertRaises(singlefile.SingleFileError):
                singlefile.create_snapshot("http://example.com", self.temp_html_filepath)
