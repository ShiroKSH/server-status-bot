from __future__ import annotations

import time
from dataclasses import dataclass

import a2s


@dataclass(frozen=True)
class ServerStatus:
    ok: bool
    error: str | None = None
    name: str | None = None
    map_name: str | None = None
    game: str | None = None
    players: int | None = None
    max_players: int | None = None
    bots: int | None = None
    ping_ms: float | None = None


def parse_addr(addr: str) -> tuple[str, int]:
    text = addr.strip()
    if not text:
        raise ValueError("empty server address")

    if text.startswith("["):
        host, _, tail = text[1:].partition("]")
        port_text = tail[1:] if tail.startswith(":") else "27015"
    elif ":" in text:
        host, port_text = text.rsplit(":", 1)
    else:
        host, port_text = text, "27015"

    host = host.strip()
    if not host:
        raise ValueError("empty server host")

    try:
        port = int(port_text.strip())
    except ValueError as exc:
        raise ValueError(f"bad server port: {port_text}") from exc

    if not 1 <= port <= 65535:
        raise ValueError(f"bad server port: {port}")
    return host, port


def _to_text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace").strip()
    return str(value).strip()


def _visible_players(address: tuple[str, int], fallback: int, timeout: float) -> int:
    try:
        players = a2s.players(address, timeout=timeout)
    except Exception:
        return fallback

    named = sum(1 for player in players if _to_text(getattr(player, "name", "")))
    return named if named or fallback == 0 else fallback


def query_server(addr: str, timeout: float = 2.5) -> ServerStatus:
    try:
        address = parse_addr(addr)
        started = time.perf_counter()
        info = a2s.info(address, timeout=timeout)
        ping_ms = (time.perf_counter() - started) * 1000.0
        fallback_players = int(getattr(info, "player_count", 0) or 0)

        return ServerStatus(
            ok=True,
            name=_to_text(getattr(info, "server_name", None)),
            map_name=_to_text(getattr(info, "map_name", None)),
            game=_to_text(getattr(info, "game", None)) or "Garry's Mod",
            players=_visible_players(address, fallback_players, timeout),
            max_players=int(getattr(info, "max_players", 0) or 0),
            bots=int(getattr(info, "bot_count", 0) or 0),
            ping_ms=ping_ms,
        )
    except Exception as exc:
        return ServerStatus(ok=False, error=str(exc))

