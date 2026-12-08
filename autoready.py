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


"""Starts the match once warmup has gone on long enough with players on both sides."""

import minqlxtended

TICK_SECONDS = 5
WARNING_SECONDS = 30


class autoready(minqlxtended.Plugin):
    _qlx_autoReadySeconds = minqlxtended.setting("qlx_autoReadySeconds", 0, minimum=0, maximum=3600)
    _qlx_autoReadyMinPlayers = minqlxtended.setting("qlx_autoReadyMinPlayers", 2, minimum=2, maximum=64)

    def __init__(self):
        super().__init__()

        self.waited = 0
        self.warned = False
        self.repeat(TICK_SECONDS, self.tick)

    @minqlxtended.hook("new_game")
    def handle_new_game(self):
        self.reset()

    def reset(self):
        self.waited = 0
        self.warned = False

    def enough_players(self):
        teams = self.teams()
        playing = len(teams["red"]) + len(teams["blue"]) + len(teams["free"])
        if playing < self._qlx_autoReadyMinPlayers:
            return False
        if teams["red"] or teams["blue"]:
            return bool(teams["red"]) and bool(teams["blue"])
        return True

    def tick(self):
        limit = self._qlx_autoReadySeconds
        game = self.game
        if not limit or game is None or game.state != minqlxtended.GameState.WARMUP or not self.enough_players():
            self.reset()
            return

        self.waited += TICK_SECONDS
        left = limit - self.waited
        if left <= 0:
            self.reset()
            self.msg("Warmup is over: the match is starting.")
            game.allready()
        elif left <= WARNING_SECONDS and not self.warned:
            self.warned = True
            self.msg(f"The match starts in ^6{left}^7 seconds, ready or not.")
