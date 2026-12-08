# minqlxtended - Extends Quake Live's dedicated server with extra functionality and scripting.
# Copyright (C) 2026 Thomas Jones <me@thomasjones.id.au>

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


"""Moves players who have lagged out to the spectators, and tells the server when the game
moves an idle one."""

import minqlxtended

CHECK_SECONDS = 5
LAGGED_PING = 999


class afk(minqlxtended.Plugin):
    _qlx_afkLagSeconds = minqlxtended.setting("qlx_afkLagSeconds", 30, minimum=0, maximum=3600)
    _qlx_afkAnnounce = minqlxtended.setting("qlx_afkAnnounce", True)

    def __init__(self):
        super().__init__()

        self.lagging = {}
        self.repeat(CHECK_SECONDS, self.check_lag)

    @minqlxtended.hook("player_disconnect")
    def handle_player_disconnect(self, player, reason):
        self.lagging.pop(player.steam_id, None)

    @minqlxtended.hook("inactivity_kick", priority=minqlxtended.Priority.LOWEST)
    def handle_inactivity_kick(self, player):
        if self._qlx_afkAnnounce:
            self.msg(f"{player.name}^7 was idle for too long.")

    def check_lag(self):
        limit = self._qlx_afkLagSeconds
        if not limit:
            self.lagging.clear()
            return

        seen = set()
        for player in self.players():
            if player.is_bot or player.team == minqlxtended.Team.SPECTATOR:
                continue
            if player.ping < LAGGED_PING:
                continue

            seen.add(player.steam_id)
            checks = self.lagging.get(player.steam_id, 0) + 1
            self.lagging[player.steam_id] = checks
            if checks * CHECK_SECONDS >= limit:
                del self.lagging[player.steam_id]
                seen.discard(player.steam_id)
                player.put("spectator")
                if self._qlx_afkAnnounce:
                    self.msg(f"{player.name}^7 lagged out and was moved to the spectators.")

        for steam_id in list(self.lagging):
            if steam_id not in seen:
                del self.lagging[steam_id]
