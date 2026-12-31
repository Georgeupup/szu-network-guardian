import unittest
from unittest.mock import Mock, patch

import requests

from szu_guardian.direct_network import DirectRoute
from szu_guardian.models import AppConfig, ZONE_AUTO, ZONE_DORMITORY, ZONE_OFFICE
from szu_guardian.network import (
    DORMITORY_LOGIN_URL,
    AuthenticationError,
    ConnectionResult,
    NetworkClient,
)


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
    if "captive.apple.com" in url:
        return response(
            url,
            text="<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>",
        )
    if "generate_204" in url:
        return response(url, status=204, text="")
    return response(url, status=404, text="")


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
        for call in session.get.call_args_list:
            self.assertNotEqual(call.args[0], DORMITORY_LOGIN_URL)
            self.assertFalse(call.kwargs["allow_redirects"])

    def test_dormitory_already_online_rechecks_external_connectivity(self):
        def probe(url, **kwargs):
            nonlocal login_attempts
            if url == DORMITORY_LOGIN_URL:
                login_attempts += 1
                return response(
                    url,
                    text='jsonpReturn({"result":0,"msg":"IP: 172.30.0.5 已经在线！"});',
                )
            if not login_attempts or not external_available:
                return response(url, text="campus login page")
            return connected_probe_response(url)

        for external_available in (True, False):
            with self.subTest(external_available=external_available):
                login_attempts = 0
                session = Mock(headers={})
                session.get.side_effect = probe
                client = NetworkClient(session=session, sleeper=lambda _: None, verify_delays=(0,))
                config = AppConfig(username="user", password="password", zone=ZONE_DORMITORY)
                progress = Mock()

                result = client.ensure_connected(config, progress_callback=progress)

                self.assertEqual(result.connected, external_available)
                self.assertEqual(login_attempts, 1)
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
        logged_in = False

        def offline_then_login_then_online(url, **kwargs):
            nonlocal logged_in
            if "172.30.255.42" in url:
                logged_in = True
                return response(
                    "http://172.30.255.42:801/eportal/portal/login/",
                    text='jsonpReturn({"result":1,"msg":"认证成功"});',
                )
            if not logged_in:
                return response("http://portal.local", text="login")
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

    def test_check_connection_falls_back_when_one_probe_fails(self):
        session = Mock()
        session.headers = {}

        def apple_302_then_miui_204(url, **kwargs):
            if "captive.apple.com" in url:
                return response(url, status=302, text="redirect")
            return connected_probe_response(url, **kwargs)

        session.get.side_effect = apple_302_then_miui_204
        client = NetworkClient(session=session, portal_session=session)

        result = client.check_connection()

        self.assertTrue(result.connected)

    def test_direct_dns_failure_still_tries_remaining_probes(self):
        session = Mock(headers={})
        session.get.side_effect = [
            connected_probe_response("https://captive.apple.com/"),
            response("http://connect.rom.miui.com/generate_204", status=204),
        ]
        client = NetworkClient(session=session)
        client.direct_route = DirectRoute("192.0.2.1", ("192.0.2.2",))
        with patch(
            "szu_guardian.direct_network.query_a_record",
            side_effect=[OSError("DNS timeout"), ["192.0.2.3"], ["192.0.2.4"]],
        ):
            result = client.check_connection()

        self.assertTrue(result.connected)
        self.assertEqual(
            [call.kwargs["headers"]["Host"] for call in session.get.call_args_list],
            ["captive.apple.com", "connect.rom.miui.com"],
        )

    def test_only_one_valid_probe_is_insufficient(self):
        session = Mock(headers={})
        session.get.side_effect = [
            connected_probe_response("http://www.msftconnecttest.com/"),
            response("http://portal.local", text="login"),
            response("http://portal.local", status=302),
            response("http://portal.local", status=204, text="login"),
        ]
        self.assertFalse(NetworkClient(session=session).check_connection().connected)
        self.assertEqual(session.get.call_count, 4)

    def test_check_connection_rejects_captive_portal_redirect(self):
        session = Mock()
        session.headers = {}
        session.get.return_value = response(
            "http://172.30.255.42/",
            status=302,
            text="portal login",
        )
        client = NetworkClient(session=session, portal_session=session)

        result = client.check_connection()

        self.assertFalse(result.connected)

    def test_teaching_ldap_bind_error_raises_authentication_error(self):
        session = Mock()
        session.headers = {}
        session.get.side_effect = [
            response("https://net.szu.edu.cn/", text="ac_id=1"),
            response(
                "https://net.szu.edu.cn/cgi-bin/get_challenge",
                text='_({"challenge":"abc123","client_ip":"172.30.1.2","error":"ok"})',
            ),
            response(
                "https://net.szu.edu.cn/cgi-bin/srun_portal",
                text='_({"error":"login_error","error_msg":"E2901: (Third party 1)bind_user2: ldap_bind error"})',
            ),
        ]
        client = NetworkClient(session=session, portal_session=session)
        config = AppConfig(username="user", password="wrong", zone=ZONE_OFFICE)

        with self.assertRaises(AuthenticationError) as ctx:
            client.send_login(config)

        self.assertIn("账号或密码错误", str(ctx.exception))
        self.assertIn("E2901", str(ctx.exception))

    def test_auto_mode_preserves_authentication_error(self):
        session = Mock()
        session.headers = {}
        client = NetworkClient(session=session, portal_session=session)
        config = AppConfig(username="user", password="wrong", zone=ZONE_AUTO)

        with (
            patch.object(
                client,
                "_login_teaching",
                side_effect=AuthenticationError("教学 / 办公区账号或密码错误"),
            ),
            patch.object(
                client,
                "_login_dormitory",
                side_effect=ConnectionError("不在宿舍区"),
            ),
        ):
            with self.assertRaises(AuthenticationError):
                client.send_login(config)

    def test_login_request_errors_do_not_expose_credentials(self):
        url = DORMITORY_LOGIN_URL + "?user_account=example&user_password=private%26value"
        for zone in (ZONE_DORMITORY, ZONE_AUTO, ZONE_OFFICE):
            for http_error in (False, True):
                with self.subTest(zone=zone, http_error=http_error):
                    session = Mock(headers={})
                    if http_error:
                        reply = requests.Response()
                        reply.url = url
                        reply.status_code = 503
                        session.get.return_value = reply
                    else:
                        session.get.side_effect = requests.ConnectTimeout(url)
                    client = NetworkClient(session=session)
                    config = AppConfig(username="example", password="private&value", zone=zone)
                    with self.assertRaises(ConnectionError) as ctx:
                        client.send_login(config)
                    detail = str(ctx.exception)
                    self.assertIn("HTTP 503" if http_error else "ConnectTimeout", detail)
                    for fragment in ("example", "private", "user_password", "/login/"):
                        self.assertNotIn(fragment, detail)

    def test_dormitory_does_not_echo_portal_text(self):
        session = Mock(headers={})
        client = NetworkClient(session=session)
        config = AppConfig(username="example", password="private", zone=ZONE_DORMITORY)
        session.get.return_value = response(
            DORMITORY_LOGIN_URL, text='cb({"result":0,"msg":"密码错误 private"});'
        )
        with self.assertRaises(AuthenticationError) as ctx:
            client.send_login(config)
        self.assertNotIn("private", str(ctx.exception))
        session.get.return_value = response(
            DORMITORY_LOGIN_URL, text='cb({"result":1,"msg":"成功 private"});'
        )
        self.assertEqual(client.send_login(config), "宿舍区认证成功")

    def test_dormitory_credential_error_raises_authentication_error(self):
        session = Mock()
        session.headers = {}
        session.get.return_value = response(
            "http://172.30.255.42:801/eportal/portal/login/",
            text='jsonpReturn({"result":0,"msg":"账号或密码错误"});',
        )
        client = NetworkClient(session=session, portal_session=session)
        config = AppConfig(username="user", password="wrong", zone=ZONE_DORMITORY)

        with self.assertRaises(AuthenticationError) as ctx:
            client.send_login(config)

        self.assertIn("宿舍区账号或密码错误", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
