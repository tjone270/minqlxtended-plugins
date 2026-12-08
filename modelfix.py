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

import minqlxtended

RESEND_DELAY = 1.0


class modelfix(minqlxtended.Plugin):
    """Fixes the "Sarge bug" in Duel: the opponent drawn with their own model.

    A client picks every other player's model when its own player configstring changes.
    In Duel the player it is viewing keeps their own model and everyone else gets the
    forced enemy model. For a spectator being put into the game, the player it is
    viewing is still the one they were following, usually the opponent. That player
    keeps their own model, Sarge unless they changed it, until the client's
    configstring next changes. Sending the client its own configstring again once it
    is in the game makes it choose again.
    """

    _qlx_modelFix = minqlxtended.setting("qlx_modelFix", True)

    @minqlxtended.hook("team_switch")
    def handle_team_switch(self, player, old_team, new_team):
        if player.is_bot or new_team == minqlxtended.Team.SPECTATOR:
            return
        game = self.game
        if not self._qlx_modelFix or game is None or game.type_short != minqlxtended.Gametype.DUEL:
            return
        self.delay(RESEND_DELAY, self.resend, player.id, player.steam_id)

    def resend(self, client_id, steam_id):
        try:
            player = self.player(client_id)
        except minqlxtended.NonexistentPlayerError:
            return
        if player is None or player.steam_id != steam_id or player.team == minqlxtended.Team.SPECTATOR:
            return
        index = minqlxtended.CS_PLAYERS + client_id
        value = minqlxtended.configstring(index)
        if value:
            self.send_configstring_to(client_id, index, value)
