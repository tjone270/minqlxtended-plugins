# minqlxtended - Extends Quake Live's dedicated server with extra functionality and scripting.
# Copyright (C) 2017-2026 Thomas Jones <me@thomasjones.id.au>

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

STD_SVFPS = 40
RATES = (40, 50, 100, 125, 200, 250, 500, 1000)
MAX_SVFPS = 250
DELTA_FRAMES = 29

class sv_fps(minqlxtended.Plugin):
    _qlx_svfps = minqlxtended.setting("qlx_svfps", STD_SVFPS)
    _qlx_svfpsMax = minqlxtended.setting("qlx_svfpsMax", MAX_SVFPS)

    def __init__(self):
        super().__init__()
        self.apply_setting()

    @minqlxtended.hook("new_game")
    def handle_new_game(self):
        self.apply_setting()

    @minqlxtended.command(("sv_fps", "svfps"), permission=5, usage="[rate]")
    def cmd_svfps(self, player, msg, channel):
        if len(msg) < 2:
            channel.reply(self.describe())
            return

        try:
            rate = int(msg[1])
        except ValueError:
            rate = None

        if rate not in self.rates():
            channel.reply(f"sv_fps must be one of {self.rate_list()}.")
            return minqlxtended.Return.STOP

        self._qlx_svfps = rate
        minqlxtended.set_cvar("sv_fps", str(rate), force=True)
        channel.reply(self.describe())

    def apply_setting(self):
        value = self.get_cvar("qlx_svfps", str, str(STD_SVFPS))
        rate = int(value) if value.isdigit() else None
        if rate not in self.rates():
            self.logger.warning("qlx_svfps is %s. sv_fps must be one of %s, so it stays at %d.",
                                value, self.rate_list(), self.current())
            return

        if rate != self.current():
            minqlxtended.set_cvar("sv_fps", str(rate), force=True)

    def rates(self):
        return [rate for rate in RATES if rate <= self._qlx_svfpsMax]

    def rate_list(self):
        return ", ".join(str(rate) for rate in self.rates())

    def current(self):
        return self.get_cvar("sv_fps", int, STD_SVFPS)

    def describe(self):
        rate = self.current()
        frame = 1000 // rate
        text = f"sv_fps is {rate}: {frame} ms frames, {1000 / frame:g} a second."
        if rate > STD_SVFPS:
            text += f" Players answering later than {DELTA_FRAMES * frame} ms get every snapshot in full."

        history = self.get_cvar("g_lagHaxHistory", int, 4)
        rewind = self.get_cvar("g_lagHaxMs", int, 80)
        if history * frame < rewind:
            text += f" Antilag reaches back {(history - 1) * frame} of {rewind} ms"
            if self.get_cvar("qlx_lagHaxAuto", bool, True):
                text += " until the next map."
            else:
                text += f". g_lagHaxHistory {-(-rewind // frame) + 1} would cover it."
        return text
