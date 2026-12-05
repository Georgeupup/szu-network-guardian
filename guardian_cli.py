from __future__ import annotations

import argparse
import getpass
import sys
import time
import warnings
from dataclasses import replace
from typing import Sequence

import requests

from szu_guardian.direct_network import DirectNetworkError
from szu_guardian.models import VALID_ZONES
from szu_guardian.monitor import MonitorController, MonitorEvent
from szu_guardian.network import NetworkClient
from szu_guardian.storage import ConfigStore


# Portal replies and transport exceptions can contain account details.
PORTAL_EVENT_MESSAGES = {
    "reconnecting": "正在认证或复查外网",
    "offline": "检测或重连失败",
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SZU 校园网守护命令行")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="只检查外网连通性")
    run = commands.add_parser(
        "run", help="在前台运行守护，可用 Ctrl+C 停止", allow_abbrev=False
    )
    for command in (check, run):
        command.add_argument(
            "--direct",
            action=argparse.BooleanOptionalAction,
            default=None,
            help="启用或关闭强制直连，默认沿用已保存的设置",
        )
    run.add_argument("--zone", choices=sorted(VALID_ZONES), help="覆盖认证区域")
    run.add_argument(
        "--interval", type=int, metavar="MINUTES", help="覆盖检测间隔（1–1440 分钟）"
    )
    run.add_argument("--username", metavar="ACCOUNT", help="本次运行使用的校园网账号")
    credential_mode = run.add_mutually_exclusive_group()
    credential_mode.add_argument(
        "--prompt-credentials",
        action="store_true",
        help="交互输入账号和密码，仅供本次运行使用",
    )
    credential_mode.add_argument(
        "--password-stdin",
        action="store_true",
        help="从标准输入读取一行密码，需同时指定 --username",
    )
    args = parser.parse_args(argv)
    if args.command == "run" and (args.username is not None) != args.password_stdin:
        run.error("--username 与 --password-stdin 必须同时使用")

    saved = ConfigStore().load()
    direct = saved.direct_mode if args.direct is None else args.direct
    if args.command == "check":
        try:
            result = NetworkClient().check_connection(direct_mode=direct)
        except (DirectNetworkError, OSError, requests.RequestException):
            print("[offline] 无法完成外网检测", flush=True)
            return 1
        status = "online" if result.connected else "offline"
        print(f"[{status}] {result.message}", flush=True)
        return 0 if result.connected else 1

    config = replace(
        saved,
        zone=saved.zone if args.zone is None else args.zone,
        interval_minutes=saved.interval_minutes if args.interval is None else args.interval,
        direct_mode=direct,
    )
    try:
        if args.password_stdin:
            if not args.username.strip():
                run.error("--username 不能为空")
            if sys.stdin.isatty():
                run.error("请通过管道传入密码，或使用 --prompt-credentials 交互输入")
            try:
                password = sys.stdin.readline().removesuffix("\n").removesuffix("\r")
            except (OSError, UnicodeError):
                run.error("无法从标准输入读取 UTF-8 密码")
            if not password:
                run.error("标准输入没有提供密码")
            config.username = args.username
            config.password = password
        elif args.prompt_credentials:
            config.username = input("校园网账号: ")
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                config.password = getpass.getpass("校园网密码: ")
        config.validate()
    except KeyboardInterrupt:
        return 130
    except (EOFError, getpass.GetPassWarning):
        run.error("请使用交互式终端输入账号和密码，例如 ssh -t")
    except ValueError as exc:
        run.error(f"{exc}。首次使用可加 --prompt-credentials，或在桌面版保存设置")

    def report(event: MonitorEvent) -> None:
        message = PORTAL_EVENT_MESSAGES.get(event.state, event.message)
        print(f"[{event.state}] {message}", flush=True)

    monitor = MonitorController(report)
    try:
        monitor.start(config)
        while monitor.running:
            time.sleep(0.2)
    except KeyboardInterrupt:
        monitor.stop()
        return 130
    return 1


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8", errors="strict")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
