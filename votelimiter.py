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


"""Keeps trusted players from being vote-kicked and limits how many votes one player can call
on a map."""

import minqlxtended

KICK_VOTES = ("kick", "clientkick")


class votelimiter(minqlxtended.Plugin):
    _qlx_voteProtectPermission = minqlxtended.setting("qlx_voteProtectPermission", 3, minimum=0, maximum=6)
    _qlx_voteLimit = minqlxtended.setting("qlx_voteLimit", 0, minimum=0, maximum=1000)
    _qlx_voteLimitExemptPermission = minqlxtended.setting("qlx_voteLimitExemptPermission", 3, minimum=0, maximum=6)

    def __init__(self):
        super().__init__()

        self.called = {}

    @minqlxtended.hook("map")
    def handle_map(self, mapname, factory):
        self.called.clear()

    @minqlxtended.hook("vote_called", priority=minqlxtended.Priority.HIGH)
    def handle_vote_called(self, caller, vote, args):
        if caller is None:
            return

        vote = vote.lower().strip()
        protect = self._qlx_voteProtectPermission
        if protect and vote in KICK_VOTES:
            target = self.kick_target(vote, args)
            if target is not None and not target.is_bot and self.db.get_permission(target) >= protect:
                caller.tell(f"{target.name}^7 can't be kicked by a vote.")
                return minqlxtended.Return.STOP_ALL

        limit = self._qlx_voteLimit
        if limit and self.called.get(caller.steam_id, 0) >= limit:
            if self.db.get_permission(caller) < self._qlx_voteLimitExemptPermission:
                caller.tell(f"You have called {limit} votes on this map, which is the limit.")
                return minqlxtended.Return.STOP_ALL

    @minqlxtended.hook("vote_started")
    def handle_vote_started(self, caller, vote, args):
        if caller is not None:
            self.called[caller.steam_id] = self.called.get(caller.steam_id, 0) + 1

    def kick_target(self, vote, args):
        """The player a kick vote names, or None."""
        args = args.strip()
        if vote == "clientkick":
            try:
                return self.player(int(args))
            except (ValueError, minqlxtended.NonexistentPlayerError):
                return None

        wanted = self.clean_text(args).lower()
        for player in self.players():
            if player.clean_name.lower() == wanted:
                return player
        return None
