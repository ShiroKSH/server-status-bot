from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_CONNECT_URL = "https://snk.wtf/redirect?ip={addr}"


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    server_addr: str
    discord_token: str
    channel_id: int
    poll_seconds: int
    timezone_name: str
    timezone: ZoneInfo
    proxy_url: str
    connect_url_template: str
    icon_url: str
    admin_key: str
    data_dir: Path

    @property
    def db_path(self) -> Path:
        return self.data_dir / "server_status.db"

    @property
    def chart_path(self) -> Path:
        return self.data_dir / "status.png"


def _text(env: Mapping[str, str], name: str, default: str = "") -> str:
    return str(env.get(name, default)).strip()


def _int(env: Mapping[str, str], name: str, default: int, minimum: int | None = None) -> int:
    raw = _text(env, name)
    if not raw:
        value = default
    else:
        try:
            value = int(raw)
        except ValueError as exc:
            raise ConfigError(f"{name} must be a number") from exc

    if minimum is not None and value < minimum:
        raise ConfigError(f"{name} must be >= {minimum}")
    return value


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env

    token = _text(env, "DISCORD_TOKEN")
    channel_id = _int(env, "DISCORD_CHANNEL_ID", 0)
    missing = []
    if not token:
        missing.append("DISCORD_TOKEN")
    if channel_id <= 0:
        missing.append("DISCORD_CHANNEL_ID")
    if missing:
        raise ConfigError("fill " + ", ".join(missing))

    timezone_name = _text(env, "TZ", "Europe/Moscow")
    try:
        timezone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise ConfigError(f"unknown TZ: {timezone_name}") from exc

    data_dir = Path(_text(env, "DATA_DIR", str(Path.cwd()))).expanduser().resolve()

    return Settings(
        server_addr=_text(env, "SERVER_ADDR", "127.0.0.1:27015"),
        discord_token=token,
        channel_id=channel_id,
        poll_seconds=_int(env, "POLL_SECONDS", 60, minimum=10),
        timezone_name=timezone_name,
        timezone=timezone,
        proxy_url=_text(env, "PROXY_URL"),
        connect_url_template=_text(env, "CONNECT_URL_TEMPLATE", DEFAULT_CONNECT_URL) or DEFAULT_CONNECT_URL,
        icon_url=_text(env, "GMOD_ICON_URL"),
        admin_key=_text(env, "SECRET_PASSPHRASE", "change-me"),
        data_dir=data_dir,
    )


def build_connect_url(template: str, addr: str) -> str:
    template = (template or DEFAULT_CONNECT_URL).strip()
    if "{addr}" in template:
        return template.replace("{addr}", addr)
    if template.endswith("="):
        return f"{template}{addr}"
    if "?" in template:
        return f"{template}&{urlencode({'ip': addr})}"
    return f"{template}?{urlencode({'ip': addr})}"
