import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlencode, urlparse

from szu_guardian.models import AppConfig, ZONE_AUTO, ZONE_DORMITORY
from szu_guardian.network import DORMITORY_LOGIN_URL, ConnectionResult, NetworkClient


def response(url, status=200, text=""):
    value = Mock()
    value.url = url
    value.status_code = status
    value.text = text
    value.headers = {}
    value.raise_for_status.return_value = None
    return value


def connected_probe_response(url, **kwargs):
    if "msftconnecttest.com" in url:
        return response(url, text="Microsoft Connect Test")
    token = parse_qs(urlparse(url).query)["wd"][0]
    value = response(url, status=302, text=token)
    value.headers = {"Location": "https://wappass.baidu.com/captcha"}
    return value


class NetworkClientTests(unittest.TestCase):
    def test_online_does_not_send_login(self):
        session = Mock()
        session.headers = {}
        session.get.side_effect = connected_probe_response
        client = NetworkClient(
            session=session,
            portal_session=session,
            sleeper=lambda _: None,
        )

        result = client.ensure_connected(
            AppConfig(
                username="user",
                password="password",
                zone=ZONE_DORMITORY,
            )
        )

        self.assertTrue(result.connected)
        self.assertEqual(session.get.call_count, 2)

    def test_baidu_verification_redirect_does_not_trigger_login(self):
        def probe(url, **kwargs):
            if "msftconnecttest.com" in url:
                return connected_probe_response(url)
            self.assertFalse(kwargs["allow_redirects"])
            result = response(url, status=302)
            query = urlencode({"backurl": url})
            result.headers["Location"] = (
                f"https://bioc-static.cdn.bcebos.com/pages/ds_svcp.html?{query}"
            )
            return result

        session = Mock(headers={})
        session.get.side_effect = probe
        client = NetworkClient(session=session)
        config = AppConfig(username="user", password="password", zone=ZONE_DORMITORY)

        result = client.ensure_connected(config)

        self.assertTrue(result.connected)
        self.assertEqual(session.get.call_count, 2)

    def test_portal_redirect_with_echoed_search_is_not_a_success(self):
        def probe(url, **kwargs):
            if "msftconnecttest.com" in url:
                return connected_probe_response(url)
            result = response(url, status=302)
            query = urlencode({"backurl": url})
            result.headers["Location"] = f"http://172.30.255.42/pages/ds_svcp.html?{query}"
            return result

        session = Mock(headers={})
        session.get.side_effect = probe
        client = NetworkClient(session=session)

        result = client.check_connection()

        self.assertFalse(result.connected)
        self.assertIn("百度响应未通过校验（HTTP 302）", result.message)

    def test_baidu_alone_does_not_establish_connectivity(self):
        def probe(url, **kwargs):
            if "msftconnecttest.com" in url:
                return response(url, text="campus login page")
            return connected_probe_response(url)

        session = Mock(headers={})
        session.get.side_effect = probe
        client = NetworkClient(session=session)

        result = client.check_connection()

        self.assertFalse(result.connected)
        self.assertIn("Microsoft响应未通过校验（HTTP 200）", result.message)

    def test_dormitory_already_online_rechecks_external_connectivity(self):
        def probe(url, **kwargs):
            if url == DORMITORY_LOGIN_URL:
                return response(
                    url,
                    text='jsonpReturn({"result":0,"msg":"IP: 172.30.0.5 已经在线！"});',
                )
            if session.get.call_count < 3 or not external_available:
                return response(url, text="campus login page")
            return connected_probe_response(url)

        for external_available in (True, False):
            with self.subTest(external_available=external_available):
                session = Mock(headers={})
                session.get.side_effect = probe
                client = NetworkClient(session=session, sleeper=lambda _: None, verify_delays=(0,))
                config = AppConfig(username="user", password="password", zone=ZONE_DORMITORY)
                progress = Mock()

                result = client.ensure_connected(config, progress_callback=progress)

                self.assertEqual(result.connected, external_available)
                self.assertEqual(session.get.call_count, 5)
                progress.assert_any_call("IP: 172.30.0.5 已经在线，正在复查外网…")
                if external_available:
                    self.assertEqual(result.message, "网络连接正常")
                else:
                    self.assertIn("已经在线", result.message)
                    self.assertIn("外网复查未通过", result.message)

    def test_expired_teaching_session_reconnects_even_when_web_is_reachable(self):
        session = Mock()
        session.headers = {}
        client = NetworkClient(
            session=session,
            portal_session=session,
            sleeper=lambda _: None,
            verify_delays=(0,),
        )
        config = AppConfig(username="user", password="password")

        with (
            patch.object(client, "_teaching_online_status", return_value=False),
            patch.object(
                client,
                "check_connection",
                return_value=ConnectionResult(True, "网络连接正常"),
            ) as check,
            patch.object(client, "send_login", return_value="认证成功") as login,
        ):
            result = client.ensure_connected(config)

        self.assertTrue(result.connected)
        login.assert_called_once_with(config, None)
        check.assert_called_once_with()

    def test_offline_sends_login_and_verifies(self):
        session = Mock()
        session.headers = {}
        calls = 0

        def offline_then_login_then_online(url, **kwargs):
            nonlocal calls
            calls += 1
            if calls <= 2:
                return response("http://portal.local", text="login")
            if calls == 3:
                return response(
                    "http://172.30.255.42:801/eportal/portal/login/",
                    text='jsonpReturn({"result":1,"msg":"认证成功"});',
                )
            return connected_probe_response(url)

        session.get.side_effect = offline_then_login_then_online
        client = NetworkClient(
            session=session,
            portal_session=session,
            sleeper=lambda _: None,
            verify_delays=(0,),
        )

        result = client.ensure_connected(
            AppConfig(
                username="user",
                password="password",
                zone="dormitory",
            )
        )

        self.assertTrue(result.connected)
        self.assertIn("自动重连", result.message)

    def test_auto_mode_tries_teaching_first(self):
        session = Mock()
        session.headers = {}
        client = NetworkClient(session=session, portal_session=session)
        config = AppConfig(
            username="user",
            password="password",
            zone=ZONE_AUTO,
        )

        with (
            patch.object(
                client,
                "_login_teaching",
                return_value="教学区认证成功",
            ) as teaching,
            patch.object(client, "_login_dormitory") as dormitory,
        ):
            result = client.send_login(config)

        self.assertEqual(result, "教学区认证成功")
        teaching.assert_called_once_with(config)
        dormitory.assert_not_called()

    def test_auto_mode_falls_back_to_dormitory(self):
        session = Mock()
        session.headers = {}
        client = NetworkClient(session=session, portal_session=session)
        config = AppConfig(
            username="user",
            password="password",
            zone=ZONE_AUTO,
        )

        with (
            patch.object(
                client,
                "_login_teaching",
                side_effect=ConnectionError("不在教学区"),
            ) as teaching,
            patch.object(
                client,
                "_login_dormitory",
                return_value="宿舍区认证成功",
            ) as dormitory,
        ):
            result = client.send_login(config)

        self.assertEqual(result, "宿舍区认证成功")
        teaching.assert_called_once_with(config)
        dormitory.assert_called_once_with(config)


if __name__ == "__main__":
    unittest.main()
