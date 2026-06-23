from __future__ import annotations

from .bot import run_bot
from .config import ConfigError, load_settings


def main() -> int:
    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"[config] {exc}")
        return 2

    run_bot(settings)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

