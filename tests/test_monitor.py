import unittest

from szu_guardian.models import AppConfig
from szu_guardian.monitor import MonitorController
from szu_guardian.network import AuthenticationError, ConnectionResult


class _FakeClient:
    def __init__(self, result):
        self.result = result

    def ensure_connected(self, config, progress_callback=None):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class MonitorControllerTests(unittest.TestCase):
    def test_ui_event_never_receives_auth_query_values(self):
        events = []
        error = RuntimeError(
            "Max retries exceeded with url: /login/?user_account=student"
            "&user_password=private%26value (Caused by timeout)"
        )
        controller = MonitorController(events.append, client_factory=lambda: _FakeClient(error))
        controller._wait_until_next_check = lambda interval: "stop"
        controller._run_loop(AppConfig(username="student", password="private&value"))
        messages = "\n".join(event.message for event in events)
        self.assertIn("user_account=***&user_password=***", messages)
        self.assertNotIn("student", messages)
        self.assertNotIn("private", messages)

    def test_failed_check_refreshes_client_before_next_cycle(self):
        clients = []
        results = [
            ConnectionResult(False, "offline"),
            ConnectionResult(True, "online"),
        ]

        def factory():
            client = _FakeClient(results[len(clients)])
            clients.append(client)
            return client

        controller = MonitorController(lambda event: None, client_factory=factory)
        controller._wait_until_next_check = lambda interval: "stop"

        controller._run_loop(AppConfig(username="u", password="p"))

        self.assertEqual(len(clients), 2)

    def test_resume_refreshes_client_immediately(self):
        clients = []

        def factory():
            client = _FakeClient(ConnectionResult(True, "online"))
            clients.append(client)
            return client

        controller = MonitorController(lambda event: None, client_factory=factory)
        wait_reasons = iter(("resume", "stop"))
        controller._wait_until_next_check = lambda interval: next(wait_reasons)

        controller._run_loop(AppConfig(username="u", password="p"))

        self.assertEqual(len(clients), 2)

    def test_consecutive_auth_errors_pause_monitoring(self):
        events = []
        clients = []

        def factory():
            client = _FakeClient(
                AuthenticationError("教学 / 办公区账号或密码错误（E2901）")
            )
            clients.append(client)
            return client

        controller = MonitorController(events.append, client_factory=factory)
        wait_reasons = iter(("interval", "stop"))
        controller._wait_until_next_check = lambda interval: next(wait_reasons)

        controller._run_loop(AppConfig(username="u", password="wrong"))

        states = [event.state for event in events]
        self.assertIn("auth_error", states)
        self.assertEqual(states[-1], "auth_paused")
        self.assertNotIn("stopped", states)

    def test_manual_check_with_unchanged_settings_keeps_auth_failure_count(self):
        config = AppConfig(username="u", password="wrong")
        events = []
        controller = MonitorController(
            events.append, client_factory=lambda: _FakeClient(AuthenticationError("密码错误"))
        )
        controller.update_config(config)
        reasons = iter(("manual", "stop"))

        def wait(_interval):
            controller.update_config(config)
            return next(reasons)

        controller._wait_until_next_check = wait
        controller._run_loop(config)

        self.assertEqual(events[-1].state, "auth_paused")

    def test_update_config_applies_new_password_on_next_cycle(self):
        seen_passwords = []
        events = []

        class _RecordingClient:
            def ensure_connected(self, config, progress_callback=None):
                seen_passwords.append(config.password)
                if config.password == "wrong":
                    raise AuthenticationError("账号或密码错误")
                return ConnectionResult(True, "网络连接正常")

        controller = MonitorController(
            events.append,
            client_factory=_RecordingClient,
        )

        def fake_wait(_interval):
            controller.update_config(AppConfig(username="u", password="fixed"))
            return "manual"

        wait_calls = 0

        def wait_once(interval):
            nonlocal wait_calls
            wait_calls += 1
            if wait_calls == 1:
                return fake_wait(interval)
            return "stop"

        controller._wait_until_next_check = wait_once
        controller._run_loop(AppConfig(username="u", password="wrong"))

        self.assertEqual(seen_passwords, ["wrong", "fixed"])
        self.assertIn("online", [event.state for event in events])


if __name__ == "__main__":
    unittest.main()
