from __future__ import annotations

import asyncio
import datetime as dt
from typing import Optional
from urllib.parse import urlparse

import aiohttp
import discord
from discord.ext import commands, tasks

from .chart import render_chart
from .config import Settings, build_connect_url
from .server_query import ServerStatus, query_server
from .storage import MonitorStore

STATUS_TITLE_PREFIX = "Статус сервера: "
CHART_FILENAME = "status.png"
ONLINE_COLOR = 0x57F287
OFFLINE_COLOR = 0xED4245


class ConnectView(discord.ui.View):
    def __init__(self, settings: Settings):
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Button(
                label="Подключиться",
                style=discord.ButtonStyle.link,
                url=build_connect_url(settings.connect_url_template, settings.server_addr),
            )
        )


def _now(settings: Settings) -> dt.datetime:
    return dt.datetime.now(settings.timezone)


def _safe(value: object, default: str = "?") -> str:
    text = str(value or "").strip()
    return text or default


def _players_line(status: ServerStatus, players: int) -> str:
    max_players = status.max_players if status.max_players is not None else "?"
    return f"{players}/{max_players}"


def build_online_embed(status: ServerStatus, settings: Settings, players: int) -> discord.Embed:
    embed = discord.Embed(
        title=f"{STATUS_TITLE_PREFIX}{settings.server_addr}",
        colour=ONLINE_COLOR,
        timestamp=_now(settings),
    )
    embed.description = (
        "**Сервер онлайн**\n"
        f"[Быстрое подключение]({build_connect_url(settings.connect_url_template, settings.server_addr)})\n"
        f"Консоль: `connect {settings.server_addr}`"
    )
    embed.add_field(name="Название", value=_safe(status.name), inline=False)
    embed.add_field(name="Карта", value=f"`{_safe(status.map_name)}`", inline=True)
    game_name = _safe(status.game, "Garry's Mod")
    embed.add_field(name="Режим", value=f"`{game_name}`", inline=True)
    embed.add_field(name="Онлайн", value=f"**{_players_line(status, players)}**", inline=True)
    if status.ping_ms is not None:
        embed.add_field(name="Пинг", value=f"`{status.ping_ms:.0f} ms`", inline=True)
    if settings.icon_url:
        embed.set_thumbnail(url=settings.icon_url)
    return embed


def build_offline_embed(status: ServerStatus, settings: Settings) -> discord.Embed:
    embed = discord.Embed(
        title=f"{STATUS_TITLE_PREFIX}{settings.server_addr}",
        colour=OFFLINE_COLOR,
        timestamp=_now(settings),
    )
    embed.description = (
        "**Сервер офлайн или не отвечает**\n"
        f"Ошибка: `{_safe(status.error, 'unknown')}`"
    )
    if settings.icon_url:
        embed.set_thumbnail(url=settings.icon_url)
    return embed


async def find_status_messages(channel: discord.abc.Messageable, addr: str) -> list[discord.Message]:
    if not hasattr(channel, "history"):
        return []

    messages: list[discord.Message] = []
    try:
        async for message in channel.history(limit=50):
            if not message.author.bot or not message.embeds:
                continue
            title = (message.embeds[0].title or "").strip()
            if title == f"{STATUS_TITLE_PREFIX}{addr}":
                messages.append(message)
    except Exception as exc:
        print(f"[warn] history scan failed: {exc}")

    messages.sort(key=lambda item: item.created_at, reverse=True)
    return messages


async def keep_single_status_message(
    channel: discord.abc.Messageable,
    addr: str,
    preferred_id: Optional[int],
) -> Optional[int]:
    messages = await find_status_messages(channel, addr)
    if not messages:
        return preferred_id

    winner = next((message for message in messages if message.id == preferred_id), messages[0])
    for message in messages:
        if message.id == winner.id:
            continue
        try:
            await message.delete()
        except Exception:
            pass
    return winner.id


async def resolve_channel(
    bot: commands.Bot,
    channel_id: int,
) -> Optional[discord.abc.Messageable]:
    channel = bot.get_channel(channel_id)
    if channel is not None:
        return channel

    try:
        return await bot.fetch_channel(channel_id)
    except discord.Forbidden:
        print(f"[error] no access to channel {channel_id}")
    except discord.NotFound:
        print(f"[error] channel {channel_id} not found")
    except Exception as exc:
        print(f"[error] fetch_channel({channel_id}) failed: {exc}")
    return None


def average(values: list[int]) -> float:
    return sum(values) / len(values) if values else 0.0


async def edit_status_message(
    message: discord.Message,
    embed: discord.Embed,
    chart_path,
    view: Optional[discord.ui.View],
) -> None:
    file = discord.File(chart_path, filename=CHART_FILENAME)
    embed.set_image(url=f"attachment://{CHART_FILENAME}")
    await message.edit(embed=embed, files=[file], attachments=[], view=view)


class ServerStatusBot(commands.Bot):
    def __init__(self, settings: Settings, store: MonitorStore):
        intents = discord.Intents.default()
        intents.guilds = True
        intents.message_content = True

        super().__init__(command_prefix="!", intents=intents)
        self.settings = settings
        self.store = store
        self.status_message_id: Optional[int] = None
        self.last_post_month: Optional[str] = None
        self._lock = asyncio.Lock()
        self._started = False

    async def on_ready(self) -> None:
        print(f"[info] logged in as {self.user} (py-cord {discord.__version__})")
        if self._started:
            return

        self._started = True
        await self.update_once()
        self.poller.change_interval(seconds=self.settings.poll_seconds)
        self.poller.start()

    @commands.command(name="statuspost")
    async def cmd_statuspost(self, ctx: commands.Context, key: str | None = None) -> None:
        if key != self.settings.admin_key:
            await ctx.reply("Неверный ключ.", mention_author=False)
            return

        await self.update_once()
        await ctx.reply("Обновил статус.", mention_author=False)

    @commands.command(name="statusreset")
    async def cmd_statusreset(self, ctx: commands.Context, key: str | None = None) -> None:
        if key != self.settings.admin_key:
            await ctx.reply("Неверный ключ.", mention_author=False)
            return

        channel = await resolve_channel(self, self.settings.channel_id)
        if channel is None:
            await ctx.reply("Канал не найден или нет прав.", mention_author=False)
            return

        for message in await find_status_messages(channel, self.settings.server_addr):
            try:
                await message.delete()
            except Exception:
                pass

        self.status_message_id = None
        self.store.set_meta("status_message_id", "")
        await self.update_once(repost=True)
        await ctx.reply("Сбросил и отправил заново.", mention_author=False)

    @commands.command(name="statusdebug")
    async def cmd_statusdebug(self, ctx: commands.Context, key: str | None = None) -> None:
        if key != self.settings.admin_key:
            await ctx.reply("Неверный ключ.", mention_author=False)
            return

        channel = await resolve_channel(self, self.settings.channel_id)
        perms = None
        if channel is not None and hasattr(channel, "guild") and channel.guild.me:
            perms = channel.permissions_for(channel.guild.me)

        text = (
            f"channel: {self.settings.channel_id}\n"
            f"status_message_id: {self.status_message_id}\n"
            f"last_post_month: {self.last_post_month}\n"
            f"poll_seconds: {self.settings.poll_seconds}\n"
            f"perms: send={getattr(perms, 'send_messages', None)}, "
            f"embed={getattr(perms, 'embed_links', None)}, "
            f"attach={getattr(perms, 'attach_files', None)}"
        )
        await ctx.reply(f"```{text}```", mention_author=False)

    @tasks.loop(seconds=60)
    async def poller(self) -> None:
        await self.update_once()

    def _this_month(self) -> str:
        return _now(self.settings).strftime("%Y-%m")

    def _load_meta(self) -> None:
        if self.status_message_id is None:
            saved_id = self.store.get_meta("status_message_id")
            self.status_message_id = int(saved_id) if saved_id and saved_id.isdigit() else None
        if self.last_post_month is None:
            self.last_post_month = self.store.get_meta("last_post_month")

    async def _reset_old_messages(self, channel: discord.abc.Messageable) -> None:
        for message in await find_status_messages(channel, self.settings.server_addr):
            try:
                await message.delete()
            except Exception:
                pass
        self.status_message_id = None
        self.store.set_meta("status_message_id", "")

    async def update_once(self, repost: bool = False) -> None:
        async with self._lock:
            channel = await resolve_channel(self, self.settings.channel_id)
            if channel is None:
                print("[error] discord channel is unavailable")
                return

            self._load_meta()
            current_month = self._this_month()
            needs_monthly_reset = self.last_post_month != current_month

            if repost or needs_monthly_reset:
                await self._reset_old_messages(channel)
                self.last_post_month = current_month
                self.store.set_meta("last_post_month", current_month)
            else:
                self.status_message_id = await keep_single_status_message(
                    channel,
                    self.settings.server_addr,
                    self.status_message_id,
                )
                if self.status_message_id:
                    self.store.set_meta("status_message_id", str(self.status_message_id))

            status = query_server(self.settings.server_addr)
            now = int(dt.datetime.now(dt.UTC).timestamp())
            players = max(0, status.players or 0) if status.ok else 0

            self.store.save_point(now, players)
            self.store.trim_old()
            points = self.store.points_since(4 * 3600)
            chart_avg = average([value for _, value in points])
            render_chart(
                points,
                title=status.name or "Garry's Mod Server",
                avg=chart_avg,
                timezone=self.settings.timezone,
                outfile=self.settings.chart_path,
            )

            embed = (
                build_online_embed(status, self.settings, players)
                if status.ok
                else build_offline_embed(status, self.settings)
            )
            view = ConnectView(self.settings)

            if self.status_message_id:
                try:
                    message = await channel.fetch_message(self.status_message_id)
                    await edit_status_message(message, embed, self.settings.chart_path, view)
                    return
                except discord.NotFound:
                    self.status_message_id = None
                    self.store.set_meta("status_message_id", "")
                except Exception as exc:
                    print(f"[error] edit failed: {exc}")
                    return

            embed.set_image(url=f"attachment://{CHART_FILENAME}")
            try:
                message = await channel.send(
                    embed=embed,
                    file=discord.File(self.settings.chart_path, filename=CHART_FILENAME),
                    view=view,
                )
            except discord.Forbidden:
                print(f"[error] no permission to send messages/files in {self.settings.channel_id}")
                return

            self.status_message_id = message.id
            self.store.set_meta("status_message_id", str(message.id))


def apply_discord_proxy(bot: commands.Bot, proxy_url: str) -> None:
    if not proxy_url:
        return

    parsed = urlparse(proxy_url)
    if not (parsed.scheme and parsed.hostname and parsed.port):
        print("[warn] bad PROXY_URL, proxy disabled")
        return

    bot.http.proxy = f"{parsed.scheme}://{parsed.hostname}:{parsed.port}"
    if parsed.username or parsed.password:
        bot.http.proxy_auth = aiohttp.BasicAuth(parsed.username or "", parsed.password or "")

    print(f"[info] discord proxy: {bot.http.proxy}")


def run_bot(settings: Settings) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    store = MonitorStore(settings.db_path)
    store.setup()

    bot = ServerStatusBot(settings, store)
    apply_discord_proxy(bot, settings.proxy_url)
    bot.run(settings.discord_token)
