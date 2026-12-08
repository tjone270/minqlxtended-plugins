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

"""Watches for clients doing what the stock game can't, and acts on it. A client running over the
frame rate, clock speed or field of view the game allows, or one that keeps going silent, raises
``input_anomaly``, and ``qlx_inputAnomalyAction`` decides what happens next.

The following cvars are used on this plugin:
    qlx_inputAnomalyAction: What to do about an input anomaly: off, log, warn, kick or ban. Default: off
    qlx_inputAnomalyBanDays: How long the ban action bans for, in days. Default: 7
    qlx_inputAnomalyRecord: Records the player's demo with every command and its results once an anomaly is
        logged. Default: 1
    qlx_inputFixPickups: Holds cg_predictItems at 0 on a client running over the stock frame rate, which
        otherwise shows each item pickup twice. Default: 1
"""

import minqlxtended
import datetime
import time

DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"

INPUT_ACTIONS = ("off", "log", "warn", "kick", "ban")
INPUT_HISTORY_LENGTH = 50
INPUT_ADMIN_PERMISSION = 3

# The stock client stops at 250 fps and never sends more than 266 commands in a second.
PICKUP_FPS = 300
PICKUP_CHECK_SECONDS = 2
PICKUP_CHECKS_OVER = 2
PICKUP_CHECKS_UNDER = 5

class anomalies(minqlxtended.Plugin):
    _qlx_inputAnomalyAction = minqlxtended.setting("qlx_inputAnomalyAction", "off")
    _qlx_inputAnomalyBanDays = minqlxtended.setting("qlx_inputAnomalyBanDays", 7)
    _qlx_inputAnomalyRecord = minqlxtended.setting("qlx_inputAnomalyRecord", True)
    _qlx_inputFixPickups = minqlxtended.setting("qlx_inputFixPickups", True)

    def __init__(self):
        super().__init__()
        # Steam ID -> what we know about a client we are holding cg_predictItems down on.
        self._pickups = {}
        self.repeat(PICKUP_CHECK_SECONDS, self.check_pickup_prediction)

    def unload(self):
        for steam_id in list(self._pickups):
            self.release_pickup_prediction(self.player(steam_id), steam_id)

    def check_pickup_prediction(self):
        """Holds cg_predictItems at 0 on clients running over the stock frame rate.

        Above about 1000 fps the client predicts an item pickup twice, so the player hears
        the sound twice and their HUD names two items. The server only gave them one."""
        if not self._qlx_inputFixPickups:
            for steam_id in list(self._pickups):
                self.release_pickup_prediction(self.player(steam_id), steam_id)
            return

        for player in self.players():
            if player.is_bot or player.connection_state != minqlxtended.ConnectionState.ACTIVE:
                continue

            state = self._pickups.get(player.steam_id)
            fast = player.input_stats.rate > PICKUP_FPS
            if state is None:
                if fast:
                    state = self._pickups[player.steam_id] = {"original": player.cvars.get("cg_predictItems", "1"),
                                                             "over": 0, "under": 0, "held": False, "told": False}
                else:
                    continue

            state["over"] = state["over"] + 1 if fast else 0
            state["under"] = 0 if fast else state["under"] + 1

            if not state["held"] and state["over"] >= PICKUP_CHECKS_OVER:
                state["held"] = True
                if state["original"] != "0":
                    self.set_predict_items(player, "0")
                    player.tell("Your frame rate is over 250, which makes your client show each item pickup twice. "
                                "^6cg_predictItems^7 is held at ^60^7 while it is, and put back afterwards.")
                    state["told"] = True
            elif state["under"] >= PICKUP_CHECKS_UNDER:
                self.release_pickup_prediction(player, player.steam_id)

    @minqlxtended.hook("userinfo")
    def handle_userinfo(self, player, changed, infostring):
        state = self._pickups.get(player.steam_id)
        if state is None or not state["held"]:
            return

        value = changed.get("cg_predictItems")
        if value is not None and value != "0":
            # They changed it back. Keep what they asked for as the value to return to.
            state["original"] = value
            self.set_predict_items(player, "0")
            if not state["told"]:
                player.tell("^6cg_predictItems^7 is held at ^60^7 while your frame rate is over 250.")
                state["told"] = True

    @minqlxtended.hook("player_disconnect")
    def handle_player_disconnect(self, player, reason):
        self.release_pickup_prediction(player, player.steam_id)

    def release_pickup_prediction(self, player, steam_id):
        state = self._pickups.pop(steam_id, None)
        if state is None or player is None or not state["held"] or state["original"] == "0":
            return
        try:
            self.set_predict_items(player, state["original"])
        except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError, ValueError):
            pass

    def set_predict_items(self, player, value):
        systeminfo = minqlxtended.configstring(minqlxtended.CS_SYSTEMINFO, False)
        self.send_configstring_to(player.id, minqlxtended.CS_SYSTEMINFO, systeminfo)
        self.send_configstring_to(player.id, minqlxtended.CS_SYSTEMINFO, f"{systeminfo}\\cg_predictItems\\{value}")

    @minqlxtended.hook("input_anomaly")
    def handle_input_anomaly(self, player, kind, value, limit):
        action = self._qlx_inputAnomalyAction.lower()
        if action == "off":
            return
        if action not in INPUT_ACTIONS:
            self.logger.warning("qlx_inputAnomalyAction is '%s'. It must be one of %s.", action,
                                ", ".join(INPUT_ACTIONS))
            return

        what = self.describe_input_anomaly(kind, value, limit)
        game = self.game
        map_name = game.map if game else "?"
        self.logger.warning("%s (%s) %s on %s.", player.clean_name, player.steam_id, what, map_name)

        key = f"minqlx:players:{player.steam_id}:input_anomalies"
        db = self.db.pipeline()
        db.lpush(key, f"{int(time.time())} {kind} {value:g} {limit:g} {map_name}")
        db.ltrim(key, 0, INPUT_HISTORY_LENGTH - 1)
        db.execute()

        if self._qlx_inputAnomalyRecord:
            player.record_demo(ucmd=minqlxtended.DemoInput.RESULTS)

        if action == "log":
            return

        for admin in self.players():
            if admin.id != player.id and self.db.has_permission(admin, INPUT_ADMIN_PERMISSION):
                admin.tell(f"{player.name}^7 {what}.")

        if action == "warn":
            player.tell(f"Your client {what}. This has been recorded.")
        elif action == "kick":
            player.kick(f"Your client {what}.")
        elif action == "ban":
            self.ban_for_input_anomaly(player, what)

    @minqlxtended.command("input", permission=INPUT_ADMIN_PERMISSION, usage="<id>")
    def cmd_input(self, player, msg, channel):
        """Shows what a player's client is sending: frame rate, clock, field of view, stalls."""
        if len(msg) < 2:
            return minqlxtended.Return.USAGE

        target_player = self.resolve_player(msg[1], channel, "Invalid ID.")
        if target_player is None:
            return

        stats = target_player.input_stats
        gaps = sum(stats.gaps)
        quick = sum(stats.gaps[:4]) * 100 // gaps if gaps else 0
        channel.reply(f"{target_player.name}^7: {stats.rate} fps (peak {stats.peak}), {quick}% of frames under 4 ms, "
                      f"clock x{stats.time_ratio:.3f} (peak x{stats.time_ratio_peak:.3f}), "
                      f"fov {stats.fov_min} to {stats.fov_max}.")
        odd = stats.odd_moves * 100 / stats.commands if stats.commands else 0
        channel.reply(f"{stats.stalls} stall(s), longest {stats.stall_longest} ms, {stats.stalls_minute} in the last "
                      f"minute. Biggest burst {stats.burst_peak} commands in a frame. "
                      f"{odd:.2f}% odd movement values, {stats.odd_buttons} odd button(s).")

        history = self.db.lrange(f"minqlx:players:{target_player.steam_id}:input_anomalies", 0, -1)
        if history:
            when, kind, value, limit, map_name = history[0].split(" ", 4)
            stamp = datetime.datetime.fromtimestamp(int(when)).strftime(DATETIME_FORMAT)
            channel.reply(f"Over a limit {len(history)} time(s). Last on {map_name}, {stamp}: "
                          f"{kind} {float(value):g} against a limit of {float(limit):g}.")

    @minqlxtended.command("watch", permission=4, usage="<id>")
    def cmd_watch(self, player, msg, channel):
        """Records a player's demo and every command with its shots and hits, for review."""
        if len(msg) < 2:
            return minqlxtended.Return.USAGE

        target_player = self.resolve_player(msg[1], channel, "Invalid ID.")
        if target_player is None:
            return

        if target_player.record_demo(ucmd=minqlxtended.DemoInput.RESULTS):
            channel.reply(f"Recording {target_player.name}^7. Their input is added from the next map.")
        else:
            channel.reply(f"{target_player.name}^7 will be recorded from their next map.")

    def describe_input_anomaly(self, kind, value, limit):
        if kind == "fps":
            return f"is running at {value:.0f} fps, where the game allows {limit:.0f}"
        if kind == "time":
            return f"has a clock running {(value - 1) * 100:.0f}% fast"
        if kind == "fov":
            return f"sent a field of view of {value:.0f}, where the game allows {limit:.0f}"
        if kind == "lag":
            return f"went silent {value:.0f} times in a minute, where the server allows {limit:.0f}"
        return f"went over the {kind} limit ({value:g} against {limit:g})"

    def ban_for_input_anomaly(self, player, what):
        """Writes the ban in the form the ban plugin reads, which then keeps the player out."""
        score = time.time() + self._qlx_inputAnomalyBanDays * 86400
        expires = datetime.datetime.fromtimestamp(score).strftime(DATETIME_FORMAT)
        reason = f"Your client {what}."

        base_key = f"minqlx:players:{player.steam_id}:bans"
        ban_id = self.db.zcard(base_key)
        db = self.db.pipeline()
        db.zadd(base_key, {ban_id: score})
        db.hset(f"{base_key}:{ban_id}", mapping={
            "expires": expires,
            "reason": reason,
            "issued": datetime.datetime.now().strftime(DATETIME_FORMAT),
            "issued_by": "anomalies",
        })
        db.execute()

        player.kick(f"You are banned until {expires}: {reason}")
