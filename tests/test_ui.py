import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from szu_guardian.models import AppConfig
from szu_guardian.monitor import MonitorEvent
from szu_guardian.storage import ConfigStore
from szu_guardian.ui import GuardianApp


class _FakeTray:
    def __init__(self, _callback):
        self.states = []
        self.notifications = []

    def start(self):
        pass

    def update(self, state):
        self.states.append(state)

    def notify(self, message):
        self.notifications.append(message)

    def stop(self):
        pass


class GuardianAppUiTests(unittest.TestCase):
    def test_auth_error_updates_status_notifies_and_keeps_waiting_state_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ConfigStore(Path(tmp) / "config.json")
            store.save(AppConfig(username="u", password="p", start_on_launch=False))
            with (
                patch("szu_guardian.ui.TrayController", _FakeTray),
                patch("szu_guardian.ui.is_autostart_enabled", return_value=False),
                patch("szu_guardian.ui.set_autostart"),
                patch("szu_guardian.ui.messagebox.showerror") as showerror,
                patch.dict("os.environ", {"SZU_GUARDIAN_DATA_DIR": tmp}),
            ):
                app = GuardianApp(store)
                try:
                    app.root.update_idletasks()
                    app._apply_event(
                        MonitorEvent(
                            "auth_error",
                            "教学 / 办公区账号或密码错误，请核对后重新输入（E2901）",
                            "error",
                        )
                    )
                    self.assertEqual(app.status_label.cget("text"), "认证失败")
                    self.assertEqual(app.meta_label.cget("text"), "请检查账号或密码")
                    self.assertIn("账号或密码错误", app.detail_label.cget("text"))
                    self.assertEqual(len(app.tray.notifications), 1)
                    self.assertEqual(showerror.call_count, 1)

                    app._apply_event(MonitorEvent("waiting", "下次检测将在 5 分钟内进行"))
                    self.assertEqual(app.status_label.cget("text"), "认证失败")
                    self.assertIn("账号或密码错误", app.detail_label.cget("text"))
                    self.assertEqual(app.meta_label.cget("text"), "下次检测将在 5 分钟内进行")

                    app._apply_event(
                        MonitorEvent(
                            "auth_paused",
                            "连续认证失败，已暂停自动重连",
                            "error",
                        )
                    )
                    self.assertEqual(app.status_label.cget("text"), "认证已暂停")
                    self.assertEqual(str(app.start_button.cget("state")), "normal")
                    self.assertEqual(str(app.stop_button.cget("state")), "disabled")
                    self.assertEqual(showerror.call_count, 1)
                finally:
                    app.is_exiting = True
                    app.root.destroy()


if __name__ == "__main__":
    unittest.main()
