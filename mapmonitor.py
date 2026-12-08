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


"""Returns an empty server to its default map."""

import minqlxtended


class mapmonitor(minqlxtended.Plugin):
    _qlx_defaultMap = minqlxtended.setting("qlx_defaultMap", "")
    _qlx_defaultMapFactory = minqlxtended.setting("qlx_defaultMapFactory", "")
    _qlx_defaultMapDelay = minqlxtended.setting("qlx_defaultMapDelay", 60, minimum=1, maximum=86400)

    def __init__(self):
        super().__init__()

        self.pending = None

    @minqlxtended.hook("player_disconnect")
    def handle_player_disconnect(self, player, reason):
        if not self._qlx_defaultMap or (self.pending is not None and self.pending.pending):
            return
        self.pending = self.delay(self._qlx_defaultMapDelay, self.return_if_empty)

    @minqlxtended.hook("player_connect")
    def handle_player_connect(self, player, is_bot):
        if not is_bot and self.pending is not None:
            self.pending.cancel()
            self.pending = None

    def return_if_empty(self):
        self.pending = None
        default = self._qlx_defaultMap
        game = self.game
        if not default or game is None or game.map.lower() == default.lower():
            return
        if any(not p.is_bot for p in self.players()):
            return

        self.logger.info("The server is empty; returning to %s.", default)
        self.change_map(default, self._qlx_defaultMapFactory or None)
