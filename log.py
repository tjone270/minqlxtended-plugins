# minqlxtended - Extends Quake Live's dedicated server with extra functionality and scripting.
# Copyright (C) 2015 Mino <mino@minomino.org>
# Copyright (C) 2016-2026 Thomas Jones <me@thomasjones.id.au>

# This file is part of minqlxtended.

# minqlxtended is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

# minqlxtended is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with minqlxtended. If not, see <http://www.gnu.org/licenses/>.

import minqlxtended
import logging
import os.path
import datetime
import socket
import os
import re

from logging.handlers import RotatingFileHandler, SysLogHandler

OUTPUTS = ("file", "syslog")


class _LiteralPlaceholders(dict):
    """A format_map mapping that leaves unknown ``{placeholders}`` in place."""

    def __missing__(self, key):
        return "{" + key + "}"


class log(minqlxtended.Plugin):
    _qlx_chatlogs = minqlxtended.setting("qlx_chatlogs", 10)
    _qlx_chatlogsSize = minqlxtended.setting("qlx_chatlogsSize", 3 * 10**6)  # 3 MB
    _qlx_chatlogsOutput = minqlxtended.setting("qlx_chatlogsOutput", "file")
    _qlx_chatlogsSyslogAddress = minqlxtended.setting("qlx_chatlogsSyslogAddress", "/dev/log")
    _qlx_chatlogsSyslogTag = minqlxtended.setting("qlx_chatlogsSyslogTag", "quakelive-{ip}-{port}")

    def __init__(self):
        super().__init__()

        self.chatlog = logging.getLogger("minqlxtended.chatlog")
        self.chatlog.setLevel(logging.INFO)
        self.chatlog.propagate = False
        for handler in self.chatlog.handlers[:]:
            self.chatlog.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass

        output = self._qlx_chatlogsOutput.strip().lower()
        if output not in OUTPUTS:
            self.logger.warning(
                f"qlx_chatlogsOutput is {self._qlx_chatlogsOutput!r}; it has to be one of {', '.join(OUTPUTS)}. Using 'file'.")
            output = "file"

        handler = self._syslog_handler() if output == "syslog" else None
        if handler is None:
            handler = self._file_handler()

        self.chatlog.addHandler(minqlxtended.queued_handler(handler))
        self.chatlog.info(f"{'=' * 29} Logger started @ {datetime.datetime.now()} {'=' * 29}")

    def _file_handler(self) -> logging.Handler:
        file_dir = os.path.join(minqlxtended.get_cvar("fs_homepath"), "chatlogs")
        if not os.path.isdir(file_dir):
            os.makedirs(file_dir)

        file_path = os.path.join(file_dir, "chat.log")
        maxlogs = self._qlx_chatlogs
        maxlogsize = self._qlx_chatlogsSize
        file_fmt = logging.Formatter("[%(asctime)s] %(message)s", "%Y-%m-%d %H:%M:%S")
        file_handler = RotatingFileHandler(file_path, encoding="utf-8", maxBytes=maxlogsize, backupCount=maxlogs)
        file_handler.setFormatter(file_fmt)
        return file_handler

    def _syslog_handler(self) -> logging.Handler | None:
        address = self._syslog_address()
        try:
            handler = SysLogHandler(address=address, facility=SysLogHandler.LOG_LOCAL0)
        except OSError as e:
            self.logger.warning(f"Could not open syslog at {address!r} ({e}); falling back to file output.")
            return None

        if handler.unixsocket and (handler.socket is None or handler.socket.fileno() < 0):
            self.logger.warning(f"Could not open syslog socket {address!r}; falling back to file output.")
            handler.close()
            return None

        handler.ident = self._syslog_tag() + ": "
        handler.setFormatter(logging.Formatter("%(message)s"))  # syslog adds its own timestamp
        return handler

    def _syslog_address(self) -> str | tuple[str, int]:
        raw = self._qlx_chatlogsSyslogAddress.strip()
        host, sep, port = raw.rpartition(":")
        if sep and host and port.isdigit():
            return (host.strip("[]"), int(port))  # "[::1]:514" -> ("::1", 514)
        return raw

    def _syslog_tag(self) -> str:
        values = _LiteralPlaceholders(
            ip=self._local_ip(),
            port=self.get_cvar("net_port") or "0",
            hostname=socket.gethostname(),
        )
        tag = self._qlx_chatlogsSyslogTag.format_map(values)
        return re.sub(r"[\s:\[\]]+", "-", tag).strip("-") or "quakelive"

    def _local_ip(self) -> str:
        net_ip = (self.get_cvar("net_ip") or "").strip()
        if net_ip and net_ip not in ("0.0.0.0", "localhost"):
            return net_ip

        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("192.0.2.1", 9))  # only the route is resolved - official test IP
                return s.getsockname()[0]
        except OSError:
            return "0.0.0.0"

    @minqlxtended.hook("player_connect", priority=minqlxtended.Priority.LOWEST)
    def handle_player_connect(self, player, is_bot):
        self.chatlog.info(f"{player.clean_name}:{player.steam_id}:{player.ip if not is_bot else 'bot'} connected.")

    @minqlxtended.hook("player_disconnect", priority=minqlxtended.Priority.LOWEST)
    def handle_player_disconnect(self, player, reason):
        if reason and reason[-1] not in ("?", "!", "."):
            reason = reason + "."

        self.chatlog.info(self.clean_text(f"{player}:{player.steam_id} {reason}"))

    @minqlxtended.hook("chat", priority=minqlxtended.Priority.LOWEST)
    def handle_chat(self, player, msg, channel, recipient):
        channel_name = ""
        if channel != "chat":
            label = f"tell {recipient}" if recipient is not None else str(channel)
            channel_name = f"[{label.upper()}] "

        self.chatlog.info(self.clean_text(f"{channel_name}<{player}:{player.steam_id}> {msg}"))

    @minqlxtended.hook("command", priority=minqlxtended.Priority.LOWEST)
    def handle_command(self, caller, command, args):
        self.chatlog.info(self.clean_text(f"[CMD] <{caller}:{caller.steam_id}> {args}"))

    @minqlxtended.hook("vote_started", priority=minqlxtended.Priority.LOWEST)
    def handle_vote_started(self, caller, vote, args):
        vote = vote.lower().strip()
        args = args.lower().strip().replace('""', "")
        if caller:
            self.chatlog.info(self.clean_text(f"[VOTE_EVENT] Vote was called: <{caller}:{caller.steam_id}> {vote} {args if args else ''}"))
        else:
            self.chatlog.info(self.clean_text(f"[VOTE_EVENT] Vote was called: <CustomVote:{minqlxtended.owner()}> {vote} {args}"))

    @minqlxtended.hook("vote_ended", priority=minqlxtended.Priority.LOWEST)
    def handle_vote_ended(self, votes, vote, args, passed):
        self.chatlog.info(self.clean_text(f"[VOTE_EVENT] Vote has ended: {votes[0]} voted yes, {votes[1]} voted no. Vote {'passed' if passed else 'failed'}."))

    @minqlxtended.hook("map", priority=minqlxtended.Priority.LOWEST)
    def handle_map(self, mapname, factory):
        self.chatlog.info(self.clean_text(f"[MAP] {mapname} ({factory})"))

    @minqlxtended.hook("game_countdown", priority=minqlxtended.Priority.LOWEST)
    def handle_game_countdown(self):
        self.chatlog.info(self.clean_text(f"[MATCH_EVENT] Match countdown started, the game will begin in {self.get_cvar('g_warmup', int)} seconds"))

    @minqlxtended.hook("game_start", priority=minqlxtended.Priority.LOWEST)
    def handle_game_start(self):
        teams = self.teams()
        if self.is_team_based_game():
            self.chatlog.info(self.clean_text(f"[MATCH_EVENT] Match has begun (Red: {len(teams['red'])}, Blue: {len(teams['blue'])})"))
        else:
            self.chatlog.info(self.clean_text(f"[MATCH_EVENT] Match has begun with {len(teams['free'])} player{'s' if len(teams['free']) != 1 else ''}"))

    @minqlxtended.hook("game_end", priority=minqlxtended.Priority.LOWEST)
    def handle_game_end(self, aborted):
        if aborted:
            self.chatlog.info(self.clean_text("[MATCH_EVENT] Match was aborted."))
        elif self.is_team_based_game() and self.game is not None:
            game = self.game
            self.chatlog.info(self.clean_text(f"[MATCH_EVENT] Match ended (Red: {game.team_scores[minqlxtended.Team.RED.index]}, Blue: {game.team_scores[minqlxtended.Team.BLUE.index]})"))
        else:
            self.chatlog.info(self.clean_text("[MATCH_EVENT] Match ended."))

    def is_team_based_game(self) -> bool:
        return minqlxtended.Gametype.from_index(self.get_cvar("g_gametype", int)).is_team_based
