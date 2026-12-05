import contextlib
import io
import unittest
from unittest.mock import patch

import guardian_cli
from szu_guardian.models import AppConfig
from szu_guardian.monitor import MonitorEvent
from szu_guardian.network import ConnectionResult


class _Monitor:
    def __init__(self, callback):
        self.callback = callback
        self.running = False

    def start(self, config):
        self.config = config
        self.callback(MonitorEvent("offline", f"portal echoed {config.password}"))

    def stop(self):
        pass


class GuardianCliTests(unittest.TestCase):
    def test_run_uses_saved_credentials_and_overrides_without_saving(self):
        config = AppConfig(username="example", password="example-secret")
        monitors = []

        def create_monitor(callback):
            monitor = _Monitor(callback)
            monitors.append(monitor)
            return monitor

        with (
            patch("guardian_cli.ConfigStore") as store,
            patch("guardian_cli.MonitorController", side_effect=create_monitor),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            store.return_value.load.return_value = config
            self.assertEqual(
                guardian_cli.main(["run", "--zone", "dormitory", "--interval", "3", "--no-direct"]),
                1,
            )
            store.return_value.save.assert_not_called()

        active = monitors[0].config
        self.assertEqual(
            (active.zone, active.interval_minutes, active.direct_mode),
            ("dormitory", 3, False),
        )
        self.assertEqual(active.password, config.password)
        self.assertNotIn(config.password, output.getvalue())
        self.assertIn("offline", output.getvalue())

    def test_check_does_not_start_monitor_or_authenticate(self):
        with (
            patch("guardian_cli.ConfigStore") as store,
            patch("guardian_cli.NetworkClient") as client,
            patch("guardian_cli.MonitorController") as monitor,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            store.return_value.load.return_value = AppConfig(direct_mode=False)
            client.return_value.check_connection.return_value = ConnectionResult(True, "online")
            self.assertEqual(guardian_cli.main(["check", "--direct"]), 0)
            client.return_value.check_connection.assert_called_once_with(direct_mode=True)
            client.return_value.ensure_connected.assert_not_called()
            monitor.assert_not_called()

    def test_invalid_run_settings_prevent_monitor_start(self):
        with (
            patch("guardian_cli.ConfigStore") as store,
            patch("guardian_cli.MonitorController") as monitor,
        ):
            store.return_value.load.return_value = AppConfig(username="example", password="example-secret")
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failure:
                guardian_cli.main(["run", "--interval", "0"])
            self.assertEqual(failure.exception.code, 2)
            monitor.assert_not_called()

    def test_run_reads_password_from_stdin_and_uses_explicit_account(self):
        saved = AppConfig(username="saved-account", password="saved-password")
        monitors = []

        def create_monitor(callback):
            monitor = _Monitor(callback)
            monitors.append(monitor)
            return monitor

        with (
            patch("guardian_cli.ConfigStore") as store,
            patch("guardian_cli.MonitorController", side_effect=create_monitor),
            patch("guardian_cli.sys.stdin", io.StringIO("  example-测试  \r\nignored")),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            store.return_value.load.return_value = saved
            self.assertEqual(
                guardian_cli.main(["run", "--username", "new-account", "--password-stdin"]),
                1,
            )
            store.return_value.save.assert_not_called()

        self.assertEqual(monitors[0].config.username, "new-account")
        self.assertEqual(monitors[0].config.password, "  example-测试  ")
        self.assertNotIn("example-测试", output.getvalue())
        self.assertIn("offline", output.getvalue())

    def test_credential_arguments_must_be_paired_and_stdin_must_not_be_empty(self):
        cases = (
            (["--username", "new-account"], ""),
            (["--password-stdin"], ""),
            (["--username", "new-account", "--password-stdin"], ""),
            (["--username", "", "--password-stdin"], "example"),
            (["--username", "new-account", "--password-stdin", "--prompt-credentials"], ""),
        )
        for args, stdin in cases:
            with (
                self.subTest(args=args),
                patch("guardian_cli.ConfigStore") as store,
                patch("guardian_cli.MonitorController") as monitor,
                patch("guardian_cli.sys.stdin", io.StringIO(stdin)),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as failure,
            ):
                store.return_value.load.return_value = AppConfig(
                    username="saved-account", password="saved-password"
                )
                guardian_cli.main(["run", *args])
            self.assertEqual(failure.exception.code, 2)
            monitor.assert_not_called()
