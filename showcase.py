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

"""A tour of the minqlxtended API that you watch from inside the game.

!showcase lists the acts and !showcase <act> runs one. !showcase api <topic> has reference
pages for the parts with nothing to watch, and !showcase selftest tries the read-only calls
and reports what worked.

Every act ends by itself after qlx_showcaseSeconds, puts back what it changed, and counts free
entity slots before it spawns anything. !showcase stop, a new game and unloading the plugin
undo all of them.

Two guards here are worth copying. Running out of entity slots ends the map with an error for
everyone, so _budget counts the free ones and leaves room for the game. add_event doesn't
check an event's parm and some parms drop the client to the menu, so _event only raises the
events in SAFE_EVENTS.

Everything needs permission level 5.
"""

import minqlxtended
import inspect
import math
import random

GLYPHS = {
    "A": ("###", "# #", "###", "# #", "# #"), "B": ("## ", "# #", "## ", "# #", "## "),
    "C": ("###", "#  ", "#  ", "#  ", "###"), "D": ("## ", "# #", "# #", "# #", "## "),
    "E": ("###", "#  ", "## ", "#  ", "###"), "F": ("###", "#  ", "## ", "#  ", "#  "),
    "G": ("###", "#  ", "# #", "# #", "###"), "H": ("# #", "# #", "###", "# #", "# #"),
    "I": ("###", " # ", " # ", " # ", "###"), "J": ("###", "  #", "  #", "# #", "###"),
    "K": ("# #", "# #", "## ", "# #", "# #"), "L": ("#  ", "#  ", "#  ", "#  ", "###"),
    "M": ("# #", "###", "###", "# #", "# #"), "N": ("# #", "## ", "###", " ##", "# #"),
    "O": ("###", "# #", "# #", "# #", "###"), "P": ("###", "# #", "###", "#  ", "#  "),
    "Q": ("###", "# #", "# #", "###", "  #"), "R": ("###", "# #", "###", "## ", "# #"),
    "S": ("###", "#  ", "###", "  #", "###"), "T": ("###", " # ", " # ", " # ", " # "),
    "U": ("# #", "# #", "# #", "# #", "###"), "V": ("# #", "# #", "# #", "# #", " # "),
    "W": ("# #", "# #", "###", "###", "# #"), "X": ("# #", "# #", " # ", "# #", "# #"),
    "Y": ("# #", "# #", "###", " # ", " # "), "Z": ("###", "  #", " # ", "#  ", "###"),
    "0": ("###", "# #", "# #", "# #", "###"), "1": (" # ", "## ", " # ", " # ", "###"),
    "2": ("###", "  #", "###", "#  ", "###"), "3": ("###", "  #", "###", "  #", "###"),
    "4": ("# #", "# #", "###", "  #", "  #"), "5": ("###", "#  ", "###", "  #", "###"),
    "6": ("###", "#  ", "###", "# #", "###"), "7": ("###", "  #", "  #", "  #", "  #"),
    "8": ("###", "# #", "###", "# #", "###"), "9": ("###", "# #", "###", "  #", "###"),
    "!": (" # ", " # ", " # ", "   ", " # "), "?": ("###", "  #", " # ", "   ", " # "),
    ".": ("   ", "   ", "   ", "   ", " # "), "-": ("   ", "   ", "###", "   ", "   "),
    " ": ("   ", "   ", "   ", "   ", "   "),
}

GLYPH_ROWS = 5
GLYPH_COLUMNS = 3
GLYPH_PITCH = GLYPH_COLUMNS + 1
GLYPH_SPACING = 26.0
MAX_WRITE_LENGTH = 8

SAFE_EVENTS = (
    minqlxtended.EntityEvent.KAMIKAZE,
    minqlxtended.EntityEvent.OBELISKEXPLODE,
    minqlxtended.EntityEvent.MISSILE_MISS,
    minqlxtended.EntityEvent.ITEM_POP,
    minqlxtended.EntityEvent.PLAYER_TELEPORT_IN,
    minqlxtended.EntityEvent.PLAYER_TELEPORT_OUT,
    minqlxtended.EntityEvent.POWERUP_QUAD,
    minqlxtended.EntityEvent.POWERUP_REGEN,
    minqlxtended.EntityEvent.POWERUP_BATTLESUIT,
    minqlxtended.EntityEvent.INVUL_IMPACT,
    minqlxtended.EntityEvent.GIB_PLAYER,
    minqlxtended.EntityEvent.JUMP_PAD,
    minqlxtended.EntityEvent.TAUNT,
    minqlxtended.EntityEvent.RAILTRAIL,
)

FIREWORK_KINDS = ("rocket", "plasma", "bfg", "grenade", "rocket")
FIREWORK_VOLLEY = 5

AWARD_FLAGS = (
    minqlxtended.EntityEffect.AWARD_EXCELLENT,
    minqlxtended.EntityEffect.AWARD_IMPRESSIVE,
    minqlxtended.EntityEffect.AWARD_GAUNTLET,
    minqlxtended.EntityEffect.AWARD_DEFEND,
    minqlxtended.EntityEffect.AWARD_CAP,
    minqlxtended.EntityEffect.AWARD_ASSIST,
)

EFFECT_FLAGS = AWARD_FLAGS + (
    minqlxtended.EntityEffect.AWARD_DENIED,
    minqlxtended.EntityEffect.TALK,
    minqlxtended.EntityEffect.CONNECTION,
    minqlxtended.EntityEffect.KAMIKAZE,
    minqlxtended.EntityEffect.TICKING,
)
EFFECT_MASK = sum(flag.value for flag in EFFECT_FLAGS)
EFFECT_SECONDS = 3

ENTITY_HEADROOM = 200

MAX_BACKLOG = 16

MAX_TOPIC_LINES = 24

HEADING = "^6"
VALUE = "^3"
WARN = "^1"
GOOD = "^2"

TRACED_EVENTS = ("frame", "damage", "weapon_fired", "cvar_changed",
                 "console_print", "set_configstring", "server_command")

ORBIT_ITEMS = ("item_health_mega", "weapon_rocketlauncher", "item_armor_body", "weapon_railgun",
               "item_quad", "weapon_lightning", "item_armor_combat", "weapon_plasmagun",
               "item_haste", "weapon_shotgun", "item_health_large", "weapon_grenadelauncher")

BALLET_RADIUS = 110.0
BALLET_TURN = 2.2
BALLET_FINALE_MS = 3000

TURRET_INTERVAL_MS = 350
TURRET_DAMAGE = 8
TURRET_BOLTS = 40

LAVA_DAMAGE = 5
REPLAY_SECONDS = 10

FLOW_EVENTS = ("game_pause", "game_unpause", "player_ready", "overtime", "respawn_delay",
               "team_lock", "workshop_downloaded", "frame_overrun")

_ACT_ATTR = "_showcase_act"

def act(name, summary, usage=""):
    """Mark a method as an act, so !showcase finds it without a hand-kept table.

    The same trick minqlxtended.command uses: stash the declaration on the function and pick
    it up off the class later. See minqlxtended._core._mark and _collect_declarations.
    """

    def wrap(func):
        func.__dict__[_ACT_ATTR] = (name, summary, usage)
        return func

    return wrap

class showcase(minqlxtended.Plugin):
    _qlx_showcaseSeconds = minqlxtended.setting("qlx_showcaseSeconds", 20.0, minimum=1.0, maximum=120.0)
    _qlx_showcaseCount = minqlxtended.setting("qlx_showcaseCount", 12, minimum=1, maximum=64)
    _qlx_showcaseMarkerItem = minqlxtended.setting("qlx_showcaseMarkerItem", "item_health_small")
    _qlx_showcasePreload = minqlxtended.setting("qlx_showcasePreload", True)
    _qlx_showcaseMusic = minqlxtended.setting("qlx_showcaseMusic", "")
    _qlx_showcaseTrace = minqlxtended.setting("qlx_showcaseTrace", False)
    _qlx_showcaseQuietEvents = minqlxtended.setting("qlx_showcaseQuietEvents", "frame", type=list)

    def __init__(self):
        super().__init__()

        self._spawned = {}
        self._overridden = set()
        self._undo = {}
        self._timers = {}
        self._counts = {}
        self._recent = []
        self._traced = []
        self._orbit = None
        self._ballet = None
        self._replay = None
        self._hits = None
        self._hit_total = 0
        self._hit_time = 0
        self._flow = False
        self._remix = ""
        self._remix_hooked = False

        self._acts = self._collect_acts()

        if self._is_team_game():
            self.add_command("showcase_teams", self.cmd_showcase_teams, permission=5)

        try:
            self.add_hook("stats", self.handle_stats)
        except (AssertionError, RuntimeError) as refusal:
            self.logger.info("Not hooking the raw stats event: %s", refusal)

        if self._qlx_showcaseTrace:
            self._arm_trace()

    def unload(self):
        self._cleanup()

    # THE COMMAND SURFACE

    @minqlxtended.command(("showcase", "sc"), permission=5, usage="[act|page] [args] - run !showcase with no arguments for the list")
    def cmd_showcase(self, player, msg, channel):
        """Performs a demonstration of what minqlxtended can do. No arguments lists them."""
        if len(msg) < 2 or msg[1].isdigit():
            self.reply_lines(player, self._index_lines(int(msg[1]) if len(msg) > 1 else 1))
            return

        name = msg[1].lower()
        entry = self._acts.get(name)
        if entry is None:
            channel.reply(f"{WARN}No act called {VALUE}{name}{WARN}.^7 Try ^6!showcase^7 for the list.")
            return

        try:
            result = entry[0](player, msg[2:], channel)
        except minqlxtended.EngineStateError as error:
            channel.reply(f"{WARN}The engine is not ready for that:^7 {error}")
            return

        if result == minqlxtended.Return.USAGE:
            channel.reply(f"^7Usage: ^6!showcase {name} {entry[2]}")

    def cmd_showcase_teams(self, player, msg, channel):
        """Shows how the teams are split, and what the team-lock flags say."""
        teams = self.teams()
        game = self.game
        locked = ", ".join(game.locked_teams) if game is not None else ""
        locked = locked or "none"
        channel.reply(f"^1RED {len(teams['red'])} ^7| ^4BLUE {len(teams['blue'])} ^7| SPEC {len(teams['spectator'])} ^7| locked: {VALUE}{locked}")

    # CUSTOM VOTES

    @minqlxtended.vote("showcase", usage="<act>", description="Runs one of the showcase acts.")
    def vote_showcase(self, caller, args):
        name = args.strip().lower().split(" ")[0]
        entry = self._acts.get(name)
        if entry is None:
            caller.tell(f"{WARN}No act called {VALUE}{name}{WARN}.^7 Try ^6!showcase^7 for the list.")
            return None

        if name == "stop":
            return minqlxtended.CustomVote("stop the showcase", "qlx !showcase stop")

        return minqlxtended.CustomVote(f"showcase: {name}", lambda: self._run_voted_act(name, caller.steam_id))

    def _run_voted_act(self, name, steam_id):
        entry = self._acts.get(name)
        if entry is None:
            return

        caller = self.player(steam_id) or minqlxtended.RconDummyPlayer()
        try:
            entry[0](caller, [], minqlxtended.CHAT_CHANNEL)
        except minqlxtended.EngineStateError as error:
            minqlxtended.CHAT_CHANNEL.reply(f"{WARN}The engine was not ready for that:^7 {error}")
        except Exception:
            self.logger.exception("Voted showcase act %s failed.", name)

    # ACTS: THE WORLD

    @act("orbit", "A ring of spinning items orbits you and follows you around.", "[id]")
    def act_orbit(self, player, args, channel):
        target = self.resolve_player(args[0], channel) if args else player
        if target is None or not self._is_ingame(target, channel):
            return

        self._undo_act("orbit")
        count = min(self._qlx_showcaseCount, 24)
        if not self._budget(count, channel):
            return

        numbers = []
        for index in range(count):
            entity = self._spawn("orbit", ORBIT_ITEMS[index % len(ORBIT_ITEMS)], target.position)
            if entity is None:
                continue
            numbers.append(entity.number)
            entity.s.apos_type = minqlxtended.TrajectoryType.LINEAR
            entity.s.apos_delta = (0.0, 180.0, 0.0)

        if not numbers:
            channel.reply(f"{WARN}Nothing spawned.^7 This gametype's item rules filtered every item in ORBIT_ITEMS.")
            return

        self._orbit = {"target": target, "numbers": numbers, "phase": 0.0}
        self.add_hook("frame", self.handle_frame_orbit)
        self._arm("orbit", self._stop_orbit, self._qlx_showcaseSeconds)

        self.play_sound("sound/items/protect.wav", target)
        channel.reply(f"{GOOD}Orbiting {target.clean_name}^7 with ^6{len(numbers)}^7 items. "
                      f"^7spawn_entity, s.apos_delta for the spin, a frame hook and link_entity to move the ring.")

    def handle_frame_orbit(self):
        """Moves the orbit ring. Hooked only while an orbit is up; see _stop_orbit."""
        state = self._orbit
        if state is None:
            return

        try:
            centre = state["target"].position
        except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
            self._undo_act("orbit")
            return

        state["phase"] = (state["phase"] + 0.05) % (2 * math.pi)
        step = (2 * math.pi) / len(state["numbers"])
        for index, number in enumerate(state["numbers"]):
            angle = state["phase"] + index * step
            self._move(number, (centre.x + math.cos(angle) * 120.0,
                                centre.y + math.sin(angle) * 120.0,
                                centre.z + 40.0))

    def _stop_orbit(self):
        self._stop_orbit_hook()
        self._free_act("orbit")

    @act("write", "Spells your text out in mid-air, in items.", "<text>")
    def act_write(self, player, args, channel):
        if not self._is_ingame(player, channel):
            return

        text = " ".join(args).upper()[:MAX_WRITE_LENGTH]
        if not text.strip():
            return minqlxtended.Return.USAGE

        unknown = sorted({character for character in text if character not in GLYPHS})
        if unknown:
            channel.reply(f"{WARN}Cannot spell^7 {''.join(unknown)}{WARN}.^7 Letters, digits and ^6! ? . -^7 only.")
            return

        cells = self._glyph_cells(text)
        self._undo_act("write")
        if not self._budget(len(cells), channel):
            return

        eye, forward, right, up = self._aim_basis(player)
        centre = [eye[axis] + forward[axis] * 260.0 for axis in range(3)]
        columns = len(text) * GLYPH_PITCH - 1

        item = self._qlx_showcaseMarkerItem
        spawned = 0
        for column, row in cells:
            across = (column - (columns - 1) / 2.0) * GLYPH_SPACING
            down = ((GLYPH_ROWS - 1) / 2.0 - row) * GLYPH_SPACING
            position = tuple(centre[axis] + right[axis] * across + up[axis] * down for axis in range(3))
            if self._spawn("write", item, position) is not None:
                spawned += 1

        if not spawned:
            channel.reply(f"{WARN}Nothing spawned.^7 This gametype's item rules probably filtered ^6{item}^7.")
            return

        self._arm("write", lambda: self._free_act("write"), self._qlx_showcaseSeconds)
        channel.reply(f"{GOOD}Wrote {text}^7 in ^6{spawned}^7 items. ^7spawn_entity at an origin worked out from ps.viewangles.")

    @act("fireworks", "Volleys of missiles burst over the spawn points, and sparks come off every player.", "[seconds]")
    def act_fireworks(self, player, args, channel):
        seconds = self._seconds(args)
        spots = minqlxtended.spawn_points()
        if not spots:
            channel.reply(f"{WARN}This map has no spawn points to fire over.")
            return

        self._undo_act("fireworks")
        if not self._budget(FIREWORK_VOLLEY * 4, channel):
            return

        origins = [(spot.s.origin.x, spot.s.origin.y, spot.s.origin.z + 40.0) for spot in spots]
        self._timers["fireworks_volley"] = self.repeat(0.3, self._launch_volley, origins)

        for target in self.players():
            self._event(target.id, minqlxtended.EntityEvent.PLAYER_TELEPORT_IN)

        self.play_sound("sound/vo_evil/excellent1.wav")
        self._arm("fireworks", lambda: None, seconds)
        channel.reply(f"{GOOD}Fireworks for {int(seconds)} seconds.^7 fire_missile straight up, in volleys from Plugin.repeat. "
                      f"Each missile's nextthink is its fuse, and the burst is the game's own explosion.")

    def _launch_volley(self, origins):
        for _ in range(FIREWORK_VOLLEY):
            self._launch_firework(random.choice(origins), random.choice(FIREWORK_KINDS))

    def _launch_firework(self, origin, kind):
        missile = minqlxtended.fire_missile(kind, origin, (random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3), 1.0))
        # Harmless, stopped by walls only, and it bursts when the fuse runs out.
        missile.damage = 0
        missile.splash_damage = 0
        missile.clipmask = minqlxtended.MASK_SOLID
        missile.nextthink = minqlxtended.level.time + random.randint(300, 650)

    @act("rain", "Items fall out of the sky over every spawn point.", "[count]")
    def act_rain(self, player, args, channel):
        count = self._count(args, 40)
        if count is None:
            return minqlxtended.Return.USAGE

        spots = minqlxtended.spawn_points()
        if not spots:
            channel.reply(f"{WARN}This map has no spawn points to rain on.")
            return

        self._undo_act("rain")
        if not self._budget(count + 1, channel):
            return

        item = self._qlx_showcaseMarkerItem
        item_id = next((entry.number for entry in minqlxtended.items() if entry.classname == item), None)
        if item_id is None:
            channel.reply(f"{WARN}No item called ^6{item}^7. Set qlx_showcaseMarkerItem to an item's classname.")
            return

        dropped = 0
        for index in range(count):
            origin = spots[index % len(spots)].s.origin
            # A thrown item falls, bounces and can be picked up, all by the game's own rules.
            entity = minqlxtended.spawn_item(item_id,
                                             int(origin.x + random.uniform(-120.0, 120.0)),
                                             int(origin.y + random.uniform(-120.0, 120.0)),
                                             int(origin.z + random.uniform(100.0, 300.0)),
                                             (random.uniform(-60.0, 60.0), random.uniform(-60.0, 60.0), 0.0))
            self._spawned.setdefault("rain", []).append((entity.number, entity.classname))
            dropped += 1

        if self._is_ingame(player, None):
            thrown = minqlxtended.drop_item(player.id, minqlxtended.ModelIndex.HEALTH25, 45.0)
            if thrown is not None:
                self._spawned.setdefault("rain", []).append((thrown, minqlxtended.Entity(thrown).classname))

        self._arm("rain", lambda: self._free_act("rain"), self._qlx_showcaseSeconds)
        channel.reply(f"{GOOD}Raining ^6{dropped}^7 items. ^7spawn_item with a velocity, which throws it as the game throws a dropped item, and one drop_item.")

    @act("constellation", "Marks every spawn point and strings rail beams between them.")
    def act_constellation(self, player, args, channel):
        spots = minqlxtended.spawn_points()
        if not spots:
            channel.reply(f"{WARN}This map has no spawn points.")
            return

        self._undo_act("constellation")
        if not self._budget(len(spots), channel):
            return

        item = self._qlx_showcaseMarkerItem
        placed = []
        for spot in spots:
            entity = self._spawn("constellation", item, spot.s.origin)
            if entity is None:
                continue
            entity.s.apos_type = minqlxtended.TrajectoryType.LINEAR
            entity.s.apos_delta = (0.0, 90.0, 0.0)
            placed.append(entity.number)

        if not placed:
            channel.reply(f"{WARN}Nothing spawned.^7 This gametype's item rules probably filtered ^6{item}^7.")
            return

        # A rail trail is drawn in the colours of the client in s.client_num. Most players have
        # their client force one colour on everyone else, so the caller's own is the only
        # other colour sure to show.
        if self._is_ingame(player, None):
            for number in placed[::2]:
                minqlxtended.Entity(number).s.client_num = player.id

        self._timers["constellation_beams"] = self.repeat(1.0, self._strike_beams, placed)
        self._arm("constellation", lambda: self._free_act("constellation"), self._qlx_showcaseSeconds)
        channel.reply(f"{GOOD}Marked ^6{len(placed)}^7 spawn points. ^7spawn_points(), a spinning apos_delta, and EV_RAILTRAIL between neighbours through s.origin2.")

    def _strike_beams(self, numbers):
        for index, number in enumerate(numbers):
            entity = minqlxtended.Entity(number)
            following = minqlxtended.Entity(numbers[(index + 1) % len(numbers)])
            if not entity.inuse or not following.inuse:
                continue
            entity.s.origin2 = following.s.origin
            self._event(number, minqlxtended.EntityEvent.RAILTRAIL)

    @act("effects", "Steps through the entity-effect flags on every other player: award sprites, the talk balloon and more.")
    def act_effects(self, player, args, channel):
        if not self._is_ingame(player, channel):
            return
        if not [target for target in self._alive() if target.id != player.id]:
            channel.reply(f"{WARN}Nobody else is alive to show them on.^7 You can't see the sprites over your own head.")
            return

        self._undo_act("effects")
        state = {"caller": player.steam_id, "ticks": 0}
        self._timers["effects_tick"] = self.repeat(0.25, self._effects_tick, state)
        self._arm("effects", self._end_effects, EFFECT_SECONDS * len(EFFECT_FLAGS))
        channel.reply(f"{GOOD}{len(EFFECT_FLAGS)} flags, {EFFECT_SECONDS} seconds each.^7 ps.e_flags on a player. "
                      f"The award flags last until reward_time, so that is written too.")

    def _effects_tick(self, state):
        per_flag = int(EFFECT_SECONDS / 0.25)
        flag = EFFECT_FLAGS[(state["ticks"] // per_flag) % len(EFFECT_FLAGS)]
        caller = self.player(state["caller"])
        if state["ticks"] % per_flag == 0 and caller is not None:
            caller.center_print(f"^6{flag.name}")
        state["ticks"] += 1

        for target in self._alive():
            if caller is not None and target.id == caller.id:
                continue
            try:
                client = target.gclient
                client.ps.e_flags = (client.ps.e_flags & ~EFFECT_MASK) | flag.value
                # The game takes the award flags off once level.time passes reward_time.
                client.reward_time = minqlxtended.level.time + 1000
            except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
                continue

    def _end_effects(self):
        for target in self.players():
            try:
                target.gclient.ps.e_flags &= ~EFFECT_MASK
            except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
                continue

    # ACTS: THE PLAYERS

    @act("lowgrav", "You go to the moon. Everyone else stays on Earth.", "[seconds]")
    def act_lowgrav(self, player, args, channel):
        if not self._is_ingame(player, channel):
            return

        seconds = self._seconds(args)
        self._undo_act("lowgrav")
        steam_id = player.steam_id
        player.gravity = 100

        self._arm("lowgrav", lambda: self._restore({steam_id: None}, "gravity"), seconds)
        player.center_print(f"^6LOW GRAVITY^7 for {int(seconds)} seconds")
        self.play_sound("sound/vo_female/one.wav", player)
        channel.reply(f"{GOOD}Your gravity is 100 for {int(seconds)} seconds.^7 Player.gravity holds one player's "
                      f"gravity, and assigning None gives it back to the game.")

    @act("party", "Quad, haste, battlesuit, regeneration and flight, for everyone.", "[seconds]")
    def act_party(self, player, args, channel):
        seconds = self._seconds(args)
        targets = self._alive()
        if not targets:
            channel.reply(f"{WARN}Nobody is alive to celebrate.")
            return

        self._undo_act("party")
        duration = int(seconds * 1000)
        for target in targets:
            target.powerups = target.powerups._replace(
                quad=duration, haste=duration, battlesuit=duration, regeneration=duration)
            target.holdable = minqlxtended.Holdable.FLIGHT

        if self._qlx_showcaseMusic:
            self.play_music(self._qlx_showcaseMusic)

        self._arm("party", self._end_party, seconds)
        self.center_print("^6PARTY TIME")
        self.tell_many(targets, f"{HEADING}Quad, haste, battlesuit, regen and flight for {int(seconds)} seconds.^7")
        channel.reply(f"{GOOD}Party for ^6{len(targets)}^7 players. ^7Powerups._replace in milliseconds, Holdable.FLIGHT, and tell_many collapsing to one broadcast.")

    def _end_party(self):
        self.stop_music()
        for target in self.players():
            try:
                if target.holdable == minqlxtended.Holdable.FLIGHT:
                    target.holdable = None
            except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
                continue

    @act("launch", "Fires players straight up, sparkling.", "[id|--all]")
    def act_launch(self, player, args, channel):
        if args and args[0] == "--all":
            targets = self._alive()
        elif args:
            resolved = self.resolve_player(args[0], channel)
            targets = [resolved] if resolved is not None else []
        elif self._is_ingame(player, channel):
            targets = [player]
        else:
            return

        launched = 0
        for target in targets:
            try:
                target.velocity = target.velocity._replace(z=900.0)
            except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
                continue
            self._event(target.id, minqlxtended.EntityEvent.JUMP_PAD)
            self._timers[f"launch_{target.id}"] = self.delay(1.2, self._sparkle, target.id)
            launched += 1

        if not launched:
            channel.reply(f"{WARN}Nobody to launch.")
            return

        channel.reply(f"{GOOD}Launched ^6{launched}^7. ^7Player.velocity._replace, then EV_JUMP_PAD and EV_PLAYER_TELEPORT_IN through add_event.")

    def _sparkle(self, client_id):
        self._event(client_id, minqlxtended.EntityEvent.PLAYER_TELEPORT_IN)

    @act("ghost", "You go noclip, invisible, untargetable and airborne.", "[seconds]")
    def act_ghost(self, player, args, channel):
        if not self._is_ingame(player, channel):
            return

        seconds = self._seconds(args)
        self._undo_act("ghost")
        before = {"noclip": player.noclip, "notarget": player.notarget, "holdable": player.holdable}
        steam_id = player.steam_id

        player.noclip = True
        player.notarget = True
        player.holdable = minqlxtended.Holdable.FLIGHT
        player.powerups = player.powerups._replace(invisibility=int(seconds * 1000))

        self._arm("ghost", lambda: self._unghost(steam_id, before), seconds)
        player.center_print("^6GHOST")
        channel.reply(f"{GOOD}You are a ghost for ^6{int(seconds)}^7 seconds. ^7noclip, notarget, an invisibility powerup and a flight holdable, all put back afterwards.")

    def _unghost(self, steam_id, before):
        target = self.player(steam_id)
        if target is None:
            return
        try:
            target.noclip = before["noclip"]
            target.notarget = before["notarget"]
            target.holdable = before["holdable"]
            target.powerups = target.powerups._replace(invisibility=0)
        except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
            pass

    @act("swap", "Two players trade places in a puff of teleport effects.", "<id> <id>")
    def act_swap(self, player, args, channel):
        if len(args) < 2:
            return minqlxtended.Return.USAGE

        first = self.resolve_player(args[0], channel)
        second = self.resolve_player(args[1], channel)
        if first is None or second is None:
            return
        if first == second:
            channel.reply(f"{WARN}Those are the same player.")
            return

        here, there = first.position, second.position
        self._event(first.id, minqlxtended.EntityEvent.PLAYER_TELEPORT_OUT)
        self._event(second.id, minqlxtended.EntityEvent.PLAYER_TELEPORT_OUT)
        first.position = there
        second.position = here
        self._event(first.id, minqlxtended.EntityEvent.PLAYER_TELEPORT_IN)
        self._event(second.id, minqlxtended.EntityEvent.PLAYER_TELEPORT_IN)

        channel.reply(f"{GOOD}Swapped {first.clean_name}^7 and {second.clean_name}^7. ^7Player.position writes straight through to ps.origin, bracketed by teleport events.")

    @act("slowmo", "Everyone slows to half speed. Except you.", "[seconds]")
    def act_slowmo(self, player, args, channel):
        seconds = self._seconds(args)
        targets = [target for target in self._alive() if target != player]
        if not targets:
            channel.reply(f"{WARN}Nobody else is alive to slow down.")
            return

        self._undo_act("slowmo")
        before = {target.steam_id: target.speed_factor for target in targets}
        for target in targets:
            target.speed_factor = 0.5

        self._arm("slowmo", lambda: self._restore(before, "speed_factor"), seconds)
        self.center_print("^6BULLET TIME")
        channel.reply(f"{GOOD}Slowed ^6{len(targets)}^7 players. ^7Player.speed_factor, which each player's own client predicts with.")

    # ACTS: THE CLIENT'S VIEW

    @act("hud", "Puts a private leaderboard in your scoreboard title. Only you see it.", "[id]")
    def act_hud(self, player, args, channel):
        target = self.resolve_player(args[0], channel) if args else player
        if target is None or not self._is_ingame(target, channel) or not self._reliable_ok(channel):
            return

        self._undo_act("hud")
        self._paint_hud(target)
        self._arm("hud", self._restore_overrides, self._qlx_showcaseSeconds)
        channel.reply(f"{GOOD}Painted a private scoreboard title for {target.clean_name}^7. "
                      f"^7Press TAB to refresh it. send_configstring_to, which chunks into bcs0/1/2 for you.")

    def _paint_hud(self, target):
        try:
            ranked = sorted(self.players(), key=lambda other: other.score, reverse=True)[:3]
        except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
            return
        board = " ^7| ".join(f"{VALUE}{other.clean_name} {other.score}" for other in ranked)
        self.send_configstring_to(target.id, minqlxtended.CS_MESSAGE, f"{HEADING}SHOWCASE ^7{board}")
        self._overridden.add((target.id, minqlxtended.CS_MESSAGE))

    @act("disco", "Rainbow scoreboard, and award sprites over everyone.", "[seconds]")
    def act_disco(self, player, args, channel):
        if not self._reliable_ok(channel):
            return

        seconds = self._seconds(args)
        self._undo_act("disco")
        self._timers["disco_tick"] = self.repeat(0.5, self._disco_tick)
        self._arm("disco", self._end_disco, seconds)
        if self._qlx_showcaseMusic:
            self.play_music(self._qlx_showcaseMusic)
        channel.reply(f"{GOOD}Disco for ^6{int(seconds)}^7 seconds. ^7Per-client configstrings, and the award bits of ps.e_flags.")

    def _disco_tick(self):
        colours = "1234567"
        for index, target in enumerate(self.players()):
            try:
                target.gclient.ps.e_flags |= AWARD_FLAGS[index % len(AWARD_FLAGS)].value
                target.gclient.reward_time = minqlxtended.level.time + 1000
            except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
                continue
            title = "".join(f"^{colours[(index + position) % len(colours)]}{character}"
                            for position, character in enumerate("SHOWCASE DISCO"))
            self.send_configstring_to(target.id, minqlxtended.CS_MESSAGE, title)
            self._overridden.add((target.id, minqlxtended.CS_MESSAGE))

    def _end_disco(self):
        self.stop_music()
        mask = 0
        for flag in AWARD_FLAGS:
            mask |= flag.value

        for target in self.players():
            try:
                target.gclient.ps.e_flags &= ~mask
            except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
                continue
        self._restore_overrides()

    # ACTS: MISSILES AND SCRIPTED ENTITIES

    @act("ballet", "Rockets circle you, then climb and burst.", "[count]")
    def act_ballet(self, player, args, channel):
        if not self._is_ingame(player, channel):
            return
        count = self._count(args, 16)
        if count is None:
            return minqlxtended.Return.USAGE

        self._undo_act("ballet")
        if not self._budget(count, channel):
            return

        seconds = self._qlx_showcaseSeconds
        now = minqlxtended.level.time
        numbers = []
        for index in range(count):
            rocket = minqlxtended.fire_missile("rocket", self._ring_point(player.position, index, count, 0.0), (0.0, 0.0, 1.0))
            # They are for looking at: no damage, walls only, and no timing out mid-dance.
            rocket.clipmask = minqlxtended.MASK_SOLID
            rocket.damage = 0
            rocket.splash_damage = 0
            rocket.nextthink = now + int(seconds * 1000) + 5000
            numbers.append(rocket.number)
            self._spawned.setdefault("ballet", []).append((rocket.number, rocket.classname))

        self._ballet = {"target": player, "numbers": numbers, "start": now,
                        "release": now + int(seconds * 1000) - BALLET_FINALE_MS, "released": False}
        self.add_hook("frame", self.handle_frame_ballet)
        self._arm("ballet", self._stop_ballet, seconds)
        channel.reply(f"{GOOD}{count} rockets.^7 fire_missile, then a frame hook writes each one's trajectory. "
                      f"The finale hands them back to the game with a short fuse.")

    def _ring_point(self, centre, index, count, turn):
        angle = turn + index * 2 * math.pi / count
        middle = (centre.x, centre.y, centre.z + 40.0)
        point = (centre.x + math.cos(angle) * BALLET_RADIUS,
                 centre.y + math.sin(angle) * BALLET_RADIUS,
                 centre.z + 40.0 + math.sin(turn * 2 + index) * 20.0)
        # Pull the ring in where a wall is closer than its radius.
        wall = minqlxtended.trace(middle, point, None, None, -1, minqlxtended.MASK_SOLID)
        if wall.fraction < 1.0:
            keep = max(0.0, wall.fraction - 24.0 / BALLET_RADIUS)
            point = tuple(middle[i] + (point[i] - middle[i]) * keep for i in range(3))
        return point

    def handle_frame_ballet(self):
        """Steers the rockets. Hooked only while the ballet is up."""
        state = self._ballet
        if state is None or state["released"]:
            return

        try:
            centre = state["target"].position
        except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
            self._undo_act("ballet")
            return

        now = minqlxtended.level.time
        turn = (now - state["start"]) / 1000.0 * BALLET_TURN
        count = len(state["numbers"])
        release = now >= state["release"]
        for index, number in enumerate(state["numbers"]):
            rocket = minqlxtended.Entity(number)
            if not rocket.inuse or rocket.classname != "rocket":
                continue  # it met a wall

            here = self._ring_point(centre, index, count, turn)
            if release:
                velocity = (0.0, 0.0, 500.0)
                rocket.nextthink = now + 400 + index * 120
            else:
                # Where it will be a moment from now, so clients draw it moving along the ring.
                ahead = self._ring_point(centre, index, count, turn + BALLET_TURN * 0.05)
                velocity = tuple((b - a) / 0.05 for a, b in zip(here, ahead))
            rocket.s.pos_base = here
            rocket.s.pos_delta = velocity
            rocket.s.pos_time = now
            rocket.r.current_origin = here
        state["released"] = release

    def _stop_ballet(self):
        if self._ballet is not None:
            self._ballet = None
            self._unhook("frame", self.handle_frame_ballet)
        self._free_act("ballet")

    @act("turret", "A plasma turret where you stand. It shoots whoever it can see, except you.", "[seconds]")
    def act_turret(self, player, args, channel):
        if not self._is_ingame(player, channel):
            return

        seconds = self._seconds(args)
        self._undo_act("turret")
        if not self._budget(1 + TURRET_BOLTS, channel):
            return

        spot = player.position
        body = minqlxtended.spawn_item(minqlxtended.ModelIndex.PLASMAGUN, int(spot.x), int(spot.y), int(spot.z) + 40)
        self._spawned.setdefault("turret", []).append((body.number, body.classname))
        owner = player.id

        def think(turret):
            turret.nextthink = minqlxtended.level.time + TURRET_INTERVAL_MS
            base = turret.r.current_origin
            muzzle = (base.x, base.y, base.z + 24.0)
            nearest = None
            for target in self._alive():
                if target.id == owner:
                    continue
                at = target.position
                aim = (at.x - muzzle[0], at.y - muzzle[1], at.z + 20.0 - muzzle[2])
                distance = math.sqrt(sum(part * part for part in aim))
                if distance < 1.0 or (nearest is not None and distance >= nearest[0]):
                    continue
                seen = minqlxtended.trace(muzzle, (at.x, at.y, at.z + 20.0), None, None, turret.number)
                if seen.entity == target.id:
                    nearest = (distance, aim)
            if nearest is not None:
                bolt = minqlxtended.fire_missile("plasma", muzzle, nearest[1])
                bolt.damage = TURRET_DAMAGE
                bolt.splash_damage = 0

        # An item with nothing in touch can't be picked up. A Python function in think runs
        # on the game's own schedule: it is called when level.time reaches nextthink.
        body.touch = None
        body.think = think
        body.nextthink = minqlxtended.level.time + 1000

        self._arm("turret", lambda: self._free_act("turret"), seconds)
        channel.reply(f"{GOOD}Turret up for {int(seconds)} seconds.^7 A Python function as the entity's think, "
                      f"trace for line of sight, fire_missile for the bolts.")

    @act("portals", "Two linked gates: one where you stand, one where you are looking.", "[seconds]")
    def act_portals(self, player, args, channel):
        if not self._is_ingame(player, channel):
            return

        seconds = self._seconds(args)
        self._undo_act("portals")
        if not self._budget(2, channel):
            return

        near = player.position
        angles = player.gclient.ps.viewangles
        pitch, yaw = math.radians(angles.x), math.radians(angles.y)
        look = (math.cos(pitch) * math.cos(yaw), math.cos(pitch) * math.sin(yaw), -math.sin(pitch))
        eye = (near.x, near.y, near.z + 26.0)
        wall = minqlxtended.trace(eye, tuple(eye[i] + look[i] * 4096.0 for i in range(3)), None, None,
                                  player.id, minqlxtended.MASK_SOLID)
        far = tuple(wall.end[i] + wall.normal[i] * 40.0 for i in range(3))
        if math.dist(far, tuple(near)) < 200.0:
            channel.reply(f"{WARN}Look at somewhere further away.")
            return

        gates = []
        for spot in (near, far):
            gate = minqlxtended.spawn_item(minqlxtended.ModelIndex.TELEPORTER, int(spot[0]), int(spot[1]), int(spot[2]) + 20)
            gates.append(gate.number)
            self._spawned.setdefault("portals", []).append((gate.number, gate.classname))

        busy = {}

        def gate_touch(exit_number):
            def touch(gate, other):
                now = minqlxtended.level.time
                if other is None or other.number >= minqlxtended.MAX_CLIENTS or now < busy.get(other.number, 0):
                    return
                way_out = minqlxtended.Entity(exit_number)
                if not way_out.inuse:
                    return
                # You arrive touching the other gate, so both ignore you for a moment.
                busy[other.number] = now + 1500
                out = way_out.r.current_origin
                facing = minqlxtended.GameClient(other.number).ps.viewangles
                minqlxtended.teleport(other.number, (out.x, out.y, out.z + 10.0), tuple(facing))
            return touch

        minqlxtended.Entity(gates[0]).touch = gate_touch(gates[1])
        minqlxtended.Entity(gates[1]).touch = gate_touch(gates[0])

        self._arm("portals", lambda: self._free_act("portals"), seconds)
        channel.reply(f"{GOOD}Gates open for {int(seconds)} seconds.^7 trace finds the far wall, a Python function "
                      f"is each gate's touch, and teleport is the game's own.")

    @act("lava", "The floor is lava. Anyone standing on the ground burns.", "[seconds]")
    def act_lava(self, player, args, channel):
        seconds = self._seconds(args)
        self._undo_act("lava")
        self._timers["lava_tick"] = self.repeat(0.5, self._lava_tick)
        self._arm("lava", lambda: None, seconds)
        self.center_print("^1THE FLOOR IS LAVA")
        channel.reply(f"{GOOD}Lava for {int(seconds)} seconds.^7 damage() goes through the game's own armour, "
                      f"knockback and kill handling.")

    def _lava_tick(self):
        for target in self._alive():
            if minqlxtended.Entity(target.id).s.ground_entity_num == minqlxtended.ENTITYNUM_NONE:
                continue
            minqlxtended.damage(target.id, LAVA_DAMAGE, -1, -1, None, None, 0, minqlxtended.Mod.LAVA)

    @act("replay", "Records your next ten seconds, then plays them back as a marker only you can see.")
    def act_replay(self, player, args, channel):
        if not self._is_ingame(player, channel):
            return

        self._undo_act("replay")
        if not self._budget(1, channel):
            return

        self._replay = {"target": player, "path": [], "start": minqlxtended.level.time, "marker": None}
        self.add_hook("frame", self.handle_frame_replay)
        self._arm("replay", self._stop_replay, REPLAY_SECONDS * 2 + 2)
        player.center_print("^6RECORDING")

    def handle_frame_replay(self):
        """Records the run, then moves the marker along it. Hooked only while a replay is up."""
        state = self._replay
        if state is None:
            return

        elapsed = minqlxtended.level.time - state["start"]
        try:
            if elapsed < REPLAY_SECONDS * 1000:
                state["path"].append((elapsed, tuple(state["target"].position)))
                return

            if state["marker"] is None:
                marker = self._spawn("replay", self._qlx_showcaseMarkerItem, state["path"][0][1])
                if marker is None:
                    self._undo_act("replay")
                    return
                # Only this one client is sent the entity.
                marker.r.sv_flags |= minqlxtended.ServerFlag.SINGLECLIENT
                marker.r.single_client = state["target"].id
                state["marker"] = marker.number
                state["target"].center_print("^6REPLAY")
        except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
            self._undo_act("replay")
            return

        played = elapsed - REPLAY_SECONDS * 1000
        path = state["path"]
        while len(path) > 1 and path[1][0] <= played:
            path.pop(0)
        self._move(state["marker"], path[0][1])
        if len(path) == 1:
            self._undo_act("replay")

    def _stop_replay(self):
        if self._replay is not None:
            self._replay = None
            self._unhook("frame", self.handle_frame_replay)
        self._free_act("replay")

    # ACTS: THE MAP

    @act("remix", "Changes the weapons on the next map load. Name one to make them all that.", "[weapon_classname]")
    def act_remix(self, player, args, channel):
        self._remix = args[0].lower() if args else ""
        if not self._remix_hooked:
            self.add_hook("map_entities", self.handle_map_entities_remix)
            self._remix_hooked = True
        what = f"every weapon becomes {VALUE}{self._remix}^7" if self._remix else "each weapon becomes the next one along"
        channel.reply(f"{GOOD}Armed.^7 On the next map or map_restart {what}. "
                      f"The map_entities event hands over the map's entities before the game spawns them.")

    def handle_map_entities_remix(self, entities):
        weapons = [entity for entity in entities if entity.get("classname", "").startswith("weapon_")]
        kinds = sorted({entity["classname"] for entity in weapons})
        for entity in weapons:
            if self._remix:
                entity["classname"] = self._remix
            else:
                entity["classname"] = kinds[(kinds.index(entity["classname"]) + 1) % len(kinds)]
        # One load only. No entity or player exists yet, so nothing else is touched here.
        self._drop_remix()

    @minqlxtended.next_frame
    def _drop_remix(self):
        if self._remix_hooked:
            self._remix_hooked = False
            self._unhook("map_entities", self.handle_map_entities_remix)

    # ACTS: NUMBERS

    @act("hits", "Shows you the damage of each hit you land.", "[seconds]")
    def act_hits(self, player, args, channel):
        if not self._is_ingame(player, channel):
            return

        seconds = self._seconds(args)
        self._undo_act("hits")
        self._hits = player.id
        self.add_hook("damage_applied", self.handle_damage_applied_hits)
        self._arm("hits", self._stop_hits, seconds)
        channel.reply(f"{GOOD}Hit numbers for {int(seconds)} seconds.^7 damage_applied reports what each hit "
                      f"took off after armour. It is hooked only while this runs.")

    def handle_damage_applied_hits(self, target, attacker, health_lost, armor_lost, dflags, mod):
        if attacker is None or attacker.id != self._hits or target.id == self._hits:
            return

        # Hits inside a second add up, and the number goes away a second after the last one.
        now = minqlxtended.level.time
        self._hit_total = self._hit_total + health_lost + armor_lost if now - self._hit_time < 1000 else health_lost + armor_lost
        self._hit_time = now
        attacker.center_print(f"^1-{self._hit_total}")

        pending = self._timers.pop("hits_clear", None)
        if pending is not None:
            pending.cancel()
        self._timers["hits_clear"] = self.delay(1.0, self._clear_hits, attacker.steam_id)

    def _clear_hits(self, steam_id):
        self._timers.pop("hits_clear", None)
        target = self.player(steam_id)
        if target is not None:
            target.center_print(" ")

    def _stop_hits(self):
        if self._hits is not None:
            self._hits = None
            self._unhook("damage_applied", self.handle_damage_applied_hits)

    @act("speed", "A speedometer in the middle of your screen.", "[seconds]")
    def act_speed(self, player, args, channel):
        if not self._is_ingame(player, channel):
            return

        seconds = self._seconds(args)
        self._undo_act("speed")
        steam_id = player.steam_id
        self._timers["speed_tick"] = self.repeat(0.2, self._speed_tick, steam_id)
        self._arm("speed", lambda: None, seconds)
        channel.reply(f"{GOOD}Speedometer for {int(seconds)} seconds.^7 Plugin.repeat, Player.velocity and center_print.")

    def _speed_tick(self, steam_id):
        target = self.player(steam_id)
        if target is None:
            return
        try:
            velocity = target.velocity
            target.center_print(f"^3{math.hypot(velocity.x, velocity.y):.0f} ^7ups")
        except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
            pass

    @act("net", "A player's input and aim numbers as the server counts them.", "[id]")
    def act_net(self, player, args, channel):
        target = self.resolve_player(args[0], channel) if args else player
        if target is None or not self._is_ingame(target, channel):
            return

        stats = target.input_stats
        odd = stats.odd_moves * 100 / stats.commands if stats.commands else 0.0
        lines = [f"{HEADING}{target.clean_name}^7: {VALUE}{stats.rate}^7 fps (peak {stats.peak}), clock x{stats.time_ratio:.3f}, "
                 f"fov {stats.fov_min} to {stats.fov_max}",
                 f"{stats.stalls} stall(s), longest {stats.stall_longest} ms. Biggest burst {stats.burst_peak} commands "
                 f"in a frame. {odd:.2f}% odd movement values."]
        for row in target.aim_stats:
            offset = "-" if row.offset is None else f"{row.offset:.2f}"
            lines.append(f"{VALUE}{minqlxtended.Weapon(row.weapon).short}^7 {'hit ' if row.hit else 'miss'} {row.shots} shots: "
                         f"offset {offset} deg, turn {row.turn:.2f} deg, fastest step {row.step_max:.0f} deg/s")
        self.reply_lines(player, lines)

    @act("smooth", "What qlx_smoothClients does, with the per-client command counts it works from.")
    def act_smooth(self, player, args, channel):
        state = "on" if self.get_cvar("qlx_smoothClients", bool) else "off"
        self.reply_lines(player, [
            f"{HEADING}qlx_smoothClients^7 is {VALUE}{state}^7. Above 40 fps a server frame often runs none of a "
            f"client's commands, or two, so everyone else sees that player stand still and then jump.",
            "With it on, their positions are evened out between snapshots. cmd0, cmd1 and cmd2+ below are the share "
            "of server frames that ran none, one, or more of each client's commands.",
        ])
        with minqlxtended.redirect_print(channel):
            minqlxtended.console_command("qlx_fps")

    @act("client", "Commands the server can hand your own client: the broadcast chat line and a screenshot.", "[shot]")
    def act_client(self, player, args, channel):
        if not self._is_ingame(player, channel):
            return

        if args and args[0].lower() == "shot":
            player.client_screenshot("showcase")
            channel.reply(f"{GOOD}player.client_screenshot(\"showcase\")^7 asked your client for a JPEG in its "
                          f"screenshots folder.")
            return

        player.bchat("player.bchat(text, seconds) puts a line here.", 6)
        self.reply_lines(player, [
            f"{HEADING}Client commands^7 {VALUE}player.bchat^7 shows the broadcast chat line with a beep, "
            f"{VALUE}player.clear_chat^7 empties the chat area and {VALUE}player.vote_ui^7 shows or hides the vote prompt.",
            f"{VALUE}player.client_record^7, {VALUE}client_stop_record^7 and {VALUE}client_screenshot^7 write files on "
            f"the player's machine. {VALUE}!showcase client shot^7 takes a screenshot on yours.",
        ])

    @act("flow", "Announces pauses, ready-ups, overtime, downloads and late frames as they happen.", "[seconds]")
    def act_flow(self, player, args, channel):
        seconds = self._seconds(args)
        self._undo_act("flow")
        for name in FLOW_EVENTS:
            self.add_hook(name, getattr(self, "handle_flow_" + name))
        self._flow = True
        self._arm("flow", self._stop_flow, seconds)
        channel.reply(f"{GOOD}Watching for {int(seconds)} seconds:^7 {', '.join(FLOW_EVENTS)}. "
                      f"All seven are gated, so they cost nothing until something hooks them.")

    def _stop_flow(self):
        if self._flow:
            self._flow = False
            for name in FLOW_EVENTS:
                self._unhook(name, getattr(self, "handle_flow_" + name))

    def handle_flow_game_pause(self, player, duration):
        who = player.clean_name if player is not None else "The server"
        length = f"a {duration} second timeout" if duration else "a pause"
        self.msg(f"{HEADING}flow^7 {who} called {length}.")

    def handle_flow_game_unpause(self):
        self.msg(f"{HEADING}flow^7 Play is back on.")

    def handle_flow_player_ready(self, player, ready):
        self.msg(f"{HEADING}flow^7 {player.clean_name} is {'ready' if ready else 'not ready'}.")

    def handle_flow_overtime(self, length):
        self.msg(f"{HEADING}flow^7 Overtime: {length} more seconds.")

    def handle_flow_respawn_delay(self, seconds):
        self.msg(f"{HEADING}flow^7 The respawn delay is now {seconds} seconds.")

    def handle_flow_team_lock(self, team, locked):
        self.msg(f"{HEADING}flow^7 The {team} team is {'locked' if locked else 'unlocked'}.")

    def handle_flow_workshop_downloaded(self, item_id, ok, result):
        outcome = "downloaded" if ok else f"failed to download (Steam result {result})"
        self.msg(f"{HEADING}flow^7 Workshop item {item_id} {outcome}.")

    def handle_flow_frame_overrun(self, late, count):
        self.msg(f"{HEADING}flow^7 {count} late frame(s), the worst by {late:.1f} ms.")

    def _unhook(self, event, handler):
        try:
            self.remove_hook(event, handler)
        except ValueError:
            pass

    # ACTS: DIAGNOSTIC AND REFERENCE

    @act("trace", "Hooks the expensive events for a while and reports what they cost.", "[on|off]")
    def act_trace(self, player, args, channel):
        wanted = args[0].lower() if args else ("off" if self._traced else "on")
        if wanted not in ("on", "off"):
            return minqlxtended.Return.USAGE

        if wanted == "off":
            self._disarm_trace()
            channel.reply(f"{GOOD}Trace off.^7 The gated events' engine handler slots are NULL again.")
            return

        minqlxtended.console_command("qlx_prof reset")
        self._arm_trace()
        self._timers["trace"] = self.delay(self._qlx_showcaseSeconds, self._disarm_trace)
        self.reply_lines(player, [
            f"{HEADING}Tracing^7 {', '.join(TRACED_EVENTS)} for {int(self._qlx_showcaseSeconds)}s.",
            "^7damage, weapon_fired and cvar_changed are gated: their engine handler slot was NULL until now.",
            "^7qlx_prof is measuring. Run ^6!showcase api diag^7 once it stops to see what it cost.",
        ])

    @act("stop", "Undoes every act, right now.")
    def act_stop(self, player, args, channel):
        self._cleanup()
        channel.reply(f"{GOOD}Everything put back.")

    @act("selftest", "Walks the read-only surface and reports what works.")
    def act_selftest(self, player, args, channel):
        results = []
        for label, probe in self._probes():
            try:
                results.append((label, "PASS", str(probe())))
            except NotImplementedError as skipped:
                results.append((label, "SKIP", str(skipped)))
            except Exception as failure:
                results.append((label, "FAIL", f"{failure.__class__.__name__}: {failure}"))

        tally = {"PASS": 0, "SKIP": 0, "FAIL": 0}
        for _, verdict, _ in results:
            tally[verdict] += 1

        colours = {"PASS": GOOD, "SKIP": VALUE, "FAIL": WARN}
        lines = [f"{colours[verdict]}{verdict}^7 {label}: {detail}" for label, verdict, detail in results]
        lines.append(f"{GOOD}{tally['PASS']} passed^7, {VALUE}{tally['SKIP']} skipped^7, {WARN}{tally['FAIL']} failed^7.")
        self.reply_lines(player, lines)

    @act("api", "The parts that can only be read, not performed.", "[topic]")
    def act_api(self, player, args, channel):
        pages = self._pages()
        if not args:
            self.reply_lines(player, [
                f"{HEADING}Reference pages:^7 " + ", ".join(f"{VALUE}{name}" for name in sorted(pages)),
                "^7Everything else is an act. Run ^6!showcase^7 for those.",
            ])
            return

        page = pages.get(args[0].lower())
        if page is None:
            channel.reply(f"{WARN}No page called {VALUE}{args[0]}{WARN}.^7 Try ^6!showcase api^7 for the list.")
            return

        lines = page(player, channel)
        if lines:
            self.reply_lines(player, lines[:MAX_TOPIC_LINES])

    # EVENT HOOKS

    @minqlxtended.hook("set_configstring")
    def handle_set_configstring_items(self, index, value):
        # Clients load an item's model only when the map's item list names it, and they read
        # that list as they load the map. This adds the orbit's items to it.
        if index != minqlxtended.CS_ITEMS or not self._qlx_showcasePreload:
            return
        wanted = {entry.number for entry in minqlxtended.items() if entry.classname in ORBIT_ITEMS}
        flags = list(value)
        for number in wanted:
            if number < len(flags):
                flags[number] = "1"
        return "".join(flags)

    @minqlxtended.hook("command")
    def handle_command(self, caller, command, args):
        self._record("command", command.name)

    @minqlxtended.hook("client_command", priority=minqlxtended.Priority.LOWEST)
    def handle_client_command(self, player, cmd):
        self._record("client_command", cmd)
        if cmd.lower().strip() == "score" and (player.id, minqlxtended.CS_MESSAGE) in self._overridden:
            self._paint_hud(player)

    @minqlxtended.hook("chat")
    def handle_chat(self, player, msg, channel, recipient):
        self._record("chat", msg[:40])

    @minqlxtended.hook("unload")
    def handle_unload(self, plugin):
        self._record("unload", plugin)

    @minqlxtended.hook("player_connect")
    def handle_player_connect(self, player, is_bot):
        self._record("player_connect", f"{player.clean_name} bot={is_bot}")

    @minqlxtended.hook("player_loaded")
    def handle_player_loaded(self, player):
        self._record("player_loaded", player.clean_name)

    @minqlxtended.hook("player_disconnect")
    def handle_player_disconnect(self, player, reason):
        self._record("player_disconnect", reason)
        self._overridden = {pair for pair in self._overridden if pair[0] != player.id}

    @minqlxtended.hook("player_spawn")
    def handle_player_spawn(self, player):
        self._record("player_spawn", player.clean_name)

    @minqlxtended.hook("kamikaze_use")
    def handle_kamikaze_use(self, player):
        self._record("kamikaze_use", player.clean_name)

    @minqlxtended.hook("kamikaze_explode")
    def handle_kamikaze_explode(self, player, is_used_on_demand):
        self._record("kamikaze_explode", f"on_demand={is_used_on_demand}")

    @minqlxtended.hook("demo_finished")
    def handle_demo_finished(self, client_id, path, size, discarded, failed):
        self._record("demo_finished", f"{path} {size}b discarded={discarded} failed={failed}")

    def handle_stats(self, stats):
        self._record("stats", stats.get("TYPE", "?"))

    @minqlxtended.hook("vote_called")
    def handle_vote_called(self, player, vote, args):
        self._record("vote_called", f"{vote} {args}")

    @minqlxtended.hook("vote_started")
    def handle_vote_started(self, caller, vote, args):
        self._record("vote_started", f"{vote} {args}")

    @minqlxtended.hook("vote_ended")
    def handle_vote_ended(self, votes, vote, args, passed):
        self._record("vote_ended", f"{vote} {votes} passed={passed}")

    @minqlxtended.hook("vote")
    def handle_vote(self, player, yes):
        self._record("vote", f"{player.clean_name} yes={yes}")

    @minqlxtended.hook("game_countdown")
    def handle_game_countdown(self):
        self._record("game_countdown", "")

    @minqlxtended.hook("game_start")
    def handle_game_start(self):
        self._record("game_start", "")

    @minqlxtended.hook("game_end")
    def handle_game_end(self, aborted):
        self._record("game_end", f"aborted={aborted}")

    @minqlxtended.hook("round_countdown")
    def handle_round_countdown(self, round_number):
        self._record("round_countdown", str(round_number))

    @minqlxtended.hook("round_start")
    def handle_round_start(self, round_number):
        self._record("round_start", str(round_number))

    @minqlxtended.hook("round_end")
    def handle_round_end(self, round_number, winning_team, time):
        self._record("round_end", f"{round_number} won by {winning_team}")

    @minqlxtended.hook("team_switch")
    def handle_team_switch(self, player, old_team, new_team):
        self._record("team_switch", f"{old_team} -> {new_team}")

    @minqlxtended.hook("team_switch_attempt")
    def handle_team_switch_attempt(self, player, old_team, new_team, target):
        self._record("team_switch_attempt", f"{old_team} -> {new_team} ({target})")

    @minqlxtended.hook("map")
    def handle_map(self, mapname, factory):
        self._record("map", f"{mapname} {factory}")
        self._stop_orbit_hook()
        self._drop_hooks()
        for handle in self._timers.values():
            handle.cancel()
        self._timers.clear()
        self._spawned.clear()
        self._overridden.clear()
        self._undo.clear()

    @minqlxtended.hook("new_game")
    def handle_new_game(self):
        self._record("new_game", "")
        self._cleanup()

    @minqlxtended.hook("kill")
    def handle_kill(self, victim, killer, mod):
        self._record("kill", f"{killer.clean_name} -> {victim.clean_name} ({mod})")

    @minqlxtended.hook("death")
    def handle_death(self, victim, killer, mod):
        self._record("death", f"{victim.clean_name} ({mod})")

    @minqlxtended.hook("objective")
    def handle_objective(self, player, kind, count):
        self._record("objective", f"{player.clean_name} {kind} = {count}")

    @minqlxtended.hook("userinfo")
    def handle_userinfo(self, player, changed, infostring):
        self._record("userinfo", ", ".join(changed))

    @minqlxtended.hook("item_pickup")
    def handle_item_pickup(self, player, item_name):
        self._record("item_pickup", f"{player.clean_name} {item_name}")


    def handle_frame(self):
        self._record("frame", "")

    def handle_damage(self, target, attacker, damage, dflags, mod):
        self._record("damage", f"{damage} ({minqlxtended.DamageFlag(dflags)!r})")

    def handle_weapon_fired(self, player, weapon):
        self._record("weapon_fired", weapon.short if weapon is not None else "?")

    def handle_cvar_changed(self, name, old_value, new_value):
        self._record("cvar_changed", f"{name}: {old_value} -> {new_value}")

    def handle_console_print(self, text):
        self._record("console_print", text.strip()[:40])

    def handle_set_configstring(self, index, value):
        self._record("set_configstring", f"{index} ({len(value)} chars)")

    def handle_server_command(self, player, cmd):
        self._record("server_command", cmd[:40])

    # THE PRINTED REFERENCE

    def _api_events(self, player, channel):
        lines = [f"{HEADING}{len(minqlxtended.EVENT_DISPATCHERS)} dispatchers.^7 Each line is the signature your handler has to take."]
        for name, dispatcher in sorted(minqlxtended.EVENT_DISPATCHERS.items()):
            params = list(inspect.signature(dispatcher.dispatch).parameters)
            gated = " (gated)" if getattr(dispatcher, "gated_handler", None) else ""
            lines.append(f"{VALUE}{name}{gated}^7({', '.join(params)}) seen {self._counts.get(name, 0)}")
        return lines

    def _api_recent(self, player, channel):
        if not self._recent:
            return [f"{HEADING}Nothing recorded yet.^7 qlx_showcaseQuietEvents is {self._qlx_showcaseQuietEvents}."]
        return [f"{HEADING}The last {min(len(self._recent), MAX_TOPIC_LINES - 1)} events:^7"] + self._recent[-(MAX_TOPIC_LINES - 1):]

    def _api_returns(self, player, channel):
        return [
            f"{HEADING}What a handler may return.^7",
            f"{VALUE}Return.NONE^7 or None - carry on to the next handler.",
            f"{VALUE}Return.STOP^7 - stop calling handlers; the event still reaches the engine.",
            f"{VALUE}Return.STOP_EVENT^7 - keep calling handlers, but cancel the event.",
            f"{VALUE}Return.STOP_ALL^7 - stop the handlers and cancel the event.",
            f"{VALUE}Return.USAGE^7 - command handlers only; prints the usage string.",
            f"{WARN}Return is a plain Enum, not an IntEnum.^7 True, False, 0 and 1 match no member at all, and get reported as a value that was not understood.",
            "^7Six dispatchers take a bare value instead: console_print, client_command, server_command and set_configstring take a str, userinfo a dict, and player_connect a str that becomes the rejection message.",
        ]

    def _api_views(self, player, channel):
        lines = [f"{HEADING}Live views onto the engine's own structs.^7 Reads and writes go straight through."]
        level = minqlxtended.level
        lines.append(f"{VALUE}level^7 time={level.time} connected={level.num_connected_clients} playing={level.num_playing_clients} entities={level.num_entities}")
        lines.append(f"{VALUE}match_state^7 locked={list(minqlxtended.match_state.team_locked)} timeouts={list(minqlxtended.match_state.timeouts_used)}")
        lines.append(f"{VALUE}server^7 state={minqlxtended.ServerState(minqlxtended.server.state)!r} restarting={minqlxtended.server.restarting}")
        lines.append(f"{VALUE}server_static^7 time={minqlxtended.server_static.time}")
        lines.append("^7Also Entity(n), GameClient(n), Client(n), Item(n) and Cvar(name) - around 1,100 attributes over eighteen structs.")
        lines.append(f"{WARN}Game thread only, and nothing checks that for you.^7 See ^6!showcase api threads^7.")
        return lines

    def _api_threads(self, player, channel):
        @minqlxtended.thread
        def probe():
            try:
                minqlxtended.reliable_status()
                verdict = f"{WARN}no error, which should not happen"
            except minqlxtended.EngineStateError as error:
                verdict = f"{GOOD}refused:^7 {error}"
            self.reply_lines(player, [
                f"{VALUE}reliable_status() from a worker thread:^7 {verdict}",
                f"{WARN}Now the hazard:^7 level.time from that same worker would not have raised at all.",
            ])

        probe()

        return [
            f"{HEADING}Scheduling, and the one rule that will crash your server.^7",
            "^7The demo calls, reliable_status and the world calls (fire_missile, temp_entity, trace, damage, radius_damage, teleport) check the calling thread and raise. The views do not: an off-thread read is an unsynchronised race, and during a game module reload it is a segfault.",
            "^7So: @minqlxtended.thread for the I/O, @minqlxtended.next_frame for the part that touches the engine. A worker is being asked for a verdict now.",
            f"{VALUE}next_frame_tasks^7 {len(minqlxtended.next_frame_tasks)}/{minqlxtended.NEXT_FRAME_TASKS_MAX} queued; the oldest is dropped on overflow.",
            f"{VALUE}frame_tasks^7 {len(minqlxtended.frame_tasks.queue)} scheduled. This plugin is holding {len(self._timers)} TimerHandle(s).",
            "^7A @thread worker cannot be cancelled, so any loop in one checks self.is_loaded. TimerHandle and next_frame already check for you.",
            "^7The module-level @minqlxtended.delay is not cancellable either, and is not in _tasks - Plugin.delay is the one that hands back a handle.",
        ]

    def _api_player(self, player, channel):
        return [
            f"{HEADING}Player.^7 Five attributes are a snapshot; everything else reads the engine live.",
            "^7Snapshot: name, team, steam_id, privileges, connection_state. update() re-reads them and raises NonexistentPlayerError once they have gone.",
            f"{VALUE}state, stats and expanded_stats^7 return None for a slot with no game client, but position, health and weapons raise EngineStateError instead.",
            f"{VALUE}Powerups are milliseconds^7, and the six-slot struct does not cover the flags or PW_FLIGHT - those want gclient.ps.powerups[Powerup.REDFLAG].",
            f"{VALUE}Privilege is never falsy^7 - every member is a non-empty string, so test == Privilege.NONE.",
            f"{VALUE}The weapons and keys setters want real bools^7 and raise TypeError on 1. holdable = None is the only thing that clears a holdable.",
            "^7Struct sequences carry _fields and _replace: player.weapons = player.weapons._replace(rl=True).",
            f"{WARN}Not performed here:^7 kick, ban, tempban, addadmin, demote. A reference plugin should not remove anyone from the server to prove that it can.",
            f"{WARN}Nor is a userinfo rewrite^7 - returning a dict from that hook merges across every other handler, and is a poor thing to demonstrate on somebody else's client.",
        ]

    def _api_game(self, player, channel):
        game = self.game
        if game is None:
            return [f"{WARN}No game.^7 Game() raises while CS_SERVERINFO is empty, which self.game turns into None - guard for it."]
        return [
            f"{HEADING}{game.type} on {game.map_title or game.map}^7 ({game.factory})",
            f"{VALUE}state^7 {game.state} {VALUE}round^7 {game.round_number} {VALUE}scores^7 {list(game.team_scores)}",
            f"{VALUE}playing^7 {game.players_playing} {VALUE}ready^7 {game.players_ready} {VALUE}paused^7 {game.paused}",
            f"{VALUE}locked^7 {', '.join(game.locked_teams) or 'none'} - a lock is not cleared by a map change, so a plugin that locks has to unlock.",
            f"{WARN}Not performed here:^7 change_map, abort, shuffle, allready. abort is map_restart - a full game module reload rather than a soft reset - and it invalidates every cached Player and every entity number this plugin is holding.",
        ]

    def _api_cvars(self, player, channel):
        lines = [f"{HEADING}This plugin's settings.^7 minqlxtended.setting is a cvar you read as an attribute, reparsed on new_game and on cvar_changed."]
        for declared in type(self)._declared_settings:
            value = getattr(self, declared.attr)
            lines.append(f"{VALUE}{declared.name}^7 = {value!r} ({type(value).__name__})")

        cvar = minqlxtended.cvar("sv_maxclients")
        if cvar is not None:
            lines.append(f"{VALUE}Cvar view^7 sv_maxclients string={cvar.string} default={cvar.default_string} flags={minqlxtended.CvarFlag(cvar.flags)!r} latched={cvar.latched_string!r}")

        lines.append("^7Assigning to a setting writes the cvar and re-reads it. Plugin.set_cvar has no force parameter - forcing is the module function, minqlxtended.set_cvar.")
        lines.append(f"{WARN}Not demonstrated:^7 set_cvar(force=True). It skips the latch and rewrites the live value while everything derived from it still reflects the old one. sv_maxclients is the only name the engine refuses, because forcing that one leaves svs.clients sized for the old count.")
        return lines

    def _api_configstrings(self, player, channel):
        serverinfo = minqlxtended.configstring_variables(minqlxtended.CS_SERVERINFO)
        sample = minqlxtended.format_infostring({"showcase": "1", "act": "api"})
        return [
            f"{HEADING}Configstrings.^7 Cached, infostring-aware, and writable per client.",
            f"{VALUE}CS_SERVERINFO^7 has {len(serverinfo)} keys; sv_hostname = {serverinfo.get('sv_hostname', '?')}",
            "^7configstring_variables hands back a shared read-only mapping - copy it before you change anything, and pass cached=False before a read-modify-write.",
            f"{VALUE}format_infostring^7 {sample} -> {minqlxtended.parse_infostring(sample)}",
            f"^7A value truncates at 1023 characters or 4095 bytes, and send_configstring_to chunks into bcs0/1/2 at {self.BIG_CONFIGSTRING_CHUNK} to stay inside one reliable command.",
            f"{WARN}Per-client sends are not remembered by the server^7, so a later write to the same index takes the override straight back off again. This plugin is tracking {len(self._overridden)} pair(s) so it can put them back.",
            f"{WARN}cs and bcs0/1/2 are not paced by the reliable guard^7 - only the cosmetic commands are. Check reliable_status().backlog before any burst of them.",
        ]

    def _api_channels(self, player, channel):
        return [
            f"{HEADING}Channels.^7 Every one of these has a reply().",
            f"{VALUE}CHAT_CHANNEL^7, the four team chat channels, CONSOLE_CHANNEL, plus a TellChannel and a ClientCommandChannel per player.",
            f"^7You were reached on {VALUE}{channel}^7. ChatChannel.reply is @next_frame, so everything a handler says lands on the same frame. MAX_MSG_LENGTH is {minqlxtended.MAX_MSG_LENGTH}.",
            f"{VALUE}reply_lines^7 joins first, so this page is one reliable command rather than seven. tell_many collapses to a broadcast when the recipients are everyone connected.",
            f"{VALUE}clean_text^7 strips colour codes: {self.clean_text('^1r^2g^4b')!r}, using re_color_tag.",
            "^7center_print raises ValueError on a double quote, and every console_command-backed method quote-checks before it runs.",
            "^7play_sound, play_music, stop_sound and stop_music all take an optional player; without one they broadcast.",
        ]

    def _api_votes(self, player, channel):
        lines = [f"{HEADING}Votes.^7 active={self.is_vote_active()} intermission={self.is_intermission()} count={self.current_vote_count()}"]
        for name, (owner, usage, description) in sorted(minqlxtended.CUSTOM_VOTES.votes.items()):
            lines.append(f"{VALUE}/cv {name} {usage}^7 - {description} ({owner})")
        lines.append(f"^7CustomVote.execute takes a vote string the engine runs, or a Python callable the framework runs through {minqlxtended.CUSTOM_VOTES.EXECUTE_COMMAND}. This plugin registers both forms.")
        lines.append("^7The manager casts the caller's own yes and announces the vote, so a callback must not do either.")
        lines.append(f"{WARN}Never call minqlxtended.callvote directly^7 - the native has no intermission guard and would destroy the end-of-match map vote. Plugin.callvote refuses properly, because is_vote_active reads true for all of intermission.")
        return lines

    def _api_maps(self, player, channel):
        @minqlxtended.thread
        def work():
            lines = [f"{HEADING}The installed-map scan.^7 It reads pk3s off disk, so this ran on a worker thread."]
            lines.append(f"{VALUE}{len(minqlxtended.installed_maps())} maps^7 and {VALUE}{len(minqlxtended.factories())} factories^7 installed.")
            if mapname:
                info = minqlxtended.map_info(mapname)
                if info is None:
                    lines.append(f"{WARN}{mapname} is not installed.")
                else:
                    arena = info.arena
                    lines.append(f"{VALUE}{info.name}^7: {arena.longname if arena else '?'} by {arena.author if arena and arena.author else 'unknown'}, bots={info.has_aas}, from {len(info.sources)} pk3(s)")
                    if arena and arena.gametypes:
                        lines.append(f"{VALUE}declares^7 {', '.join(gametype.title for gametype in arena.gametypes)}")
                    lines.append(f"{VALUE}worldspawn^7 {len(minqlxtended.map_worldspawn(mapname))} keys, {VALUE}entities^7 {len(minqlxtended.map_entities(mapname))} shipped in the BSP")
            lines.append("^7map_supports returns None rather than False when a map declares nothing at all - the two mean different things.")
            self.reply_lines(player, lines)

        game = self.game
        mapname = game.map if game is not None else ""
        work()
        return None

    def _api_db(self, player, channel):
        try:
            database = self.db
        except RuntimeError as error:
            return [
                f"{WARN}No database driver.^7 {error}",
                "^7qlx_database names it. Permission checks fail closed, so with no database only qlx_owner can run anything gated - including this command.",
            ]

        lines = [f"{HEADING}Database.^7 Driver is {type(database).__name__}."]
        try:
            lines.append(f"{VALUE}your permission^7 {database.get_permission(player)}")
        except Exception as error:
            lines.append(f"{WARN}permission lookup failed:^7 {error}")
        lines.append("^7The mapping interface is db['key'], and anything else forwards straight through to redis-py: db.zadd, db.mget and the rest.")
        lines.append("^7Permissions are cached for qlx_permissionCacheTime and evicted on any write. The owner always reads as 5, ahead of the cache.")
        lines.append(f"{WARN}It fails closed^7 - with Redis down, every permission-gated command is silently refused rather than erroring.")
        return lines

    def _api_diag(self, player, channel):
        status = minqlxtended.reliable_status()
        lines = [
            f"{HEADING}minqlxtended {minqlxtended.__version__}^7, plugins {minqlxtended.plugins_version()}, up {str(minqlxtended.uptime()).split('.')[0]}",
            f"{VALUE}reliable^7 enabled={status.enabled} watermark={status.watermark} burst={status.burst} backlog={status.backlog} worst={status.worst_backlog} on slot {status.worst_slot}",
            "^7Every client has a 64-slot ring; past it the client aborts with 'a reliable command was cycled out'.",
            f"{VALUE}perf trampoline^7 {minqlxtended.perf_trampoline()}",
            f"{VALUE}plugins loaded^7 {', '.join(sorted(self.plugins))}",
            f"{VALUE}this plugin^7 {len(self.hooks)} hooks, {len(self.commands)} commands, {len(self._acts)} acts, tracing {len(self._traced)}.",
            "^7qlx_prof's own report is going to your channel now, through redirect_print.",
        ]
        with minqlxtended.redirect_print(channel):
            minqlxtended.console_command("qlx_prof")
        return lines

    def _api_demos(self, player, channel):
        return [
            f"{HEADING}Server-side demo recording.^7",
            f"{VALUE}sv_demoRecord^7 {minqlxtended.get_cvar('sv_demoRecord')} {VALUE}sv_demoDir^7 {minqlxtended.get_cvar('sv_demoDir')} {VALUE}sv_demoNameFormat^7 {minqlxtended.get_cvar('sv_demoNameFormat')}",
            "^7player.record_demo() and stop_demo() override sv_demoRecord for one slot, and demo_status gives back (recording, requested, path).",
            "^7The final byte count arrives with the demo_finished event, not from demo_status - while it is still writing, the bytes are at path + '.part'.",
            f"{WARN}There is no size cap, quota or disk check anywhere in the recorder.^7 Sixteen recorded players is roughly a gigabyte an hour, so pair every start with a stop - which is why no act here starts one.",
        ]

    def _api_enums(self, player, channel):
        families = ("Team", "Gametype", "Weapon", "Powerup", "Holdable", "MeansOfDeath",
                    "Privilege", "ConnectionState", "GameState", "RoundState", "EntityEvent",
                    "EntityEffect", "TrajectoryType", "DamageFlag", "Objective")
        lines = [f"{HEADING}Constant families.^7 Every one of them is an enum now."]
        for name in families:
            family = getattr(minqlxtended, name)
            members = list(family)
            lines.append(f"{VALUE}{name}^7 {len(members)} members, e.g. {', '.join(member.name for member in members[:4])}")
        lines.append(f"^7The string ones compare as strings, so player.team == 'spectator' works. But index and title shadow str's own methods - Gametype.CA.title is {minqlxtended.Gametype.CA.title!r}, not 'Ca'.")
        lines.append(f"^7Weapon.RAILGUN.short is {minqlxtended.Weapon.RAILGUN.short!r}, which is the field name in the Weapons struct sequence.")
        return lines

    def _api_entities(self, player, channel):
        live = list(minqlxtended.entities())
        classnames = {}
        for entity in live:
            classnames[entity.classname] = classnames.get(entity.classname, 0) + 1
        top = sorted(classnames.items(), key=lambda pair: pair[1], reverse=True)[:6]
        return [
            f"{HEADING}{len(live)} entities in use^7 of {minqlxtended.MAX_GENTITIES}, and {len(list(minqlxtended.items()))} items in bg_itemlist.",
            f"{VALUE}commonest^7 " + ", ".join(f"{name} x{count}" for name, count in top),
            f"{VALUE}this plugin is holding^7 {sum(len(entries) for entries in self._spawned.values())} spawned entities.",
            "^7entities() skips freed slots by default, and it must: G_FreeEntity leaves classname a dangling pointer that it never clears.",
            "^7Item classnames spawn two frames late through G_SpawnItem; everything else spawns immediately.",
            "^7To move a linked entity, write s.origin, s.pos_base and r.current_origin, then link_entity. Spawn points never need it.",
            f"{WARN}Never assign to think, touch, use, die or the other function pointers.^7 They refuse a Python callable but accept any integer, which is an arbitrary jump on the next G_RunFrame.",
            f"{WARN}spawn_item, drop_item and drop_holdable do not check the array for headroom^7 - they reach G_Error, which ends the map for everyone. This plugin counts first; see _budget.",
        ]

    # HELPERS

    def _collect_acts(self):
        collected = {}
        for klass in reversed(type(self).__mro__):
            for attribute, value in vars(klass).items():
                declaration = getattr(value, "__dict__", {}).get(_ACT_ATTR)
                if declaration is not None:
                    collected[declaration[0]] = (getattr(self, attribute), declaration[1], declaration[2])
        return collected

    def _pages(self):
        return {name[len("_api_"):]: getattr(self, name)
                for name in dir(type(self)) if name.startswith("_api_")}

    def _index_lines(self, page):
        per_page = MAX_TOPIC_LINES - 2
        names = list(self._acts)
        pages = (len(names) + per_page - 1) // per_page
        page = max(1, min(page, pages))
        width = max(len(name) for name in names)
        lines = [f"{HEADING}showcase^7 - {len(names)} acts, page {page} of {pages}. ^6!showcase <act>^7 runs one."]
        for name in names[(page - 1) * per_page:page * per_page]:
            _, summary, usage = self._acts[name]
            lines.append(f"{VALUE}{name.ljust(width)}^7 {usage + ' ' if usage else ''}{summary}")
        if page < pages:
            lines.append(f"^6!showcase {page + 1}^7 for more.")
        return lines

    def _wrap(self, names, per_line=6):
        return [", ".join(names[index:index + per_line]) for index in range(0, len(names), per_line)]

    def _glyph_cells(self, text):
        """The lit cells of *text*, as (column, row) in a grid GLYPH_PITCH wide per letter."""
        cells = []
        for index, character in enumerate(text):
            glyph = GLYPHS[character]
            for row in range(GLYPH_ROWS):
                for column in range(GLYPH_COLUMNS):
                    if glyph[row][column] == "#":
                        cells.append((index * GLYPH_PITCH + column, row))
        return cells

    def _aim_basis(self, player):
        """The player's eye point, and a flat right/up basis on the plane facing them."""
        yaw = math.radians(player.gclient.ps.viewangles.y)
        origin = player.position
        eye = (origin.x, origin.y, origin.z + 40.0)
        forward = (math.cos(yaw), math.sin(yaw), 0.0)
        right = (math.sin(yaw), -math.cos(yaw), 0.0)
        up = (0.0, 0.0, 1.0)
        return eye, forward, right, up

    def _seconds(self, args):
        try:
            return max(1.0, min(float(args[0]), 120.0)) if args else self._qlx_showcaseSeconds
        except ValueError:
            return self._qlx_showcaseSeconds

    def _count(self, args, ceiling):
        if not args:
            return min(self._qlx_showcaseCount, ceiling)
        try:
            return max(1, min(int(args[0]), ceiling))
        except ValueError:
            return None

    def _is_team_game(self):
        game = self.game
        return game is not None and game.is_team_based

    def _is_ingame(self, player, channel):
        """Whether *player* is a real client. A console caller is an RconDummyPlayer."""
        try:
            player.id
        except (minqlxtended.NonexistentPlayerError, NotImplementedError):
            if channel is not None:
                channel.reply(f"{WARN}That one needs to be run from in the game^7, not the console.")
            return False
        return True

    def _alive(self):
        alive = []
        for target in self.players():
            try:
                if target.team != minqlxtended.Team.SPECTATOR and target.is_alive:
                    alive.append(target)
            except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
                continue
        return alive

    def _budget(self, wanted, channel):
        """Refuse to spawn unless the entity array can take it with room left over."""
        free = minqlxtended.MAX_GENTITIES - len(list(minqlxtended.entities()))
        if free - wanted >= ENTITY_HEADROOM:
            return True
        channel.reply(f"{WARN}Not enough room.^7 {free} entity slots free; this wants {wanted} and has to leave {ENTITY_HEADROOM} for the game.")
        return False

    def _reliable_ok(self, channel):
        status = minqlxtended.reliable_status()
        if status.backlog <= MAX_BACKLOG:
            return True
        channel.reply(f"{WARN}The reliable queue is {status.backlog} deep.^7 Configstring writes are not paced by the guard, so this would risk dropping clients.")
        return False

    def _spawn(self, owner, classname, origin):
        # spawnflags 1 is "suspended": without it the game drops an item to the floor.
        entity = minqlxtended.spawn_entity(classname, {"origin": tuple(origin), "spawnflags": 1})
        if entity is not None:
            # An item with nothing in touch can't be picked up.
            entity.touch = None
            self._spawned.setdefault(owner, []).append((entity.number, classname))
        return entity

    def _move(self, number, position):
        entity = minqlxtended.Entity(number)
        if not entity.inuse:
            return
        entity.s.origin = position
        entity.s.pos_base = position
        entity.r.current_origin = position
        minqlxtended.link_entity(number)

    def _event(self, entity_id, event):
        """Raise an entity event, refusing anything outside the parm-free whitelist."""
        if event not in SAFE_EVENTS:
            raise ValueError(f"{event!r} is not in SAFE_EVENTS; its parm would reach cgame unchecked.")
        minqlxtended.add_event(entity_id, event)

    def _free_act(self, owner):
        for number, classname in self._spawned.pop(owner, ()):
            entity = minqlxtended.Entity(number)
            if entity.inuse and entity.classname == classname:
                minqlxtended.remove_entity(number)

    def _restore(self, before, attribute):
        for steam_id, value in before.items():
            target = self.player(steam_id)
            if target is None:
                continue
            try:
                setattr(target, attribute, value)
            except (minqlxtended.NonexistentPlayerError, minqlxtended.EngineStateError):
                continue

    def _restore_overrides(self):
        for client_id, index in self._overridden:
            try:
                self.send_configstring_to(client_id, index, minqlxtended.configstring(index))
            except (ValueError, minqlxtended.EngineStateError):
                continue
        self._overridden.clear()

    def _arm(self, name, undo, seconds):
        """Register an act's undo and the timer that will run it."""
        self._undo[name] = undo
        self._timers[name] = self.delay(seconds, self._undo_act, name)

    def _undo_act(self, name):
        for key in [key for key in self._timers if key == name or key.startswith(name + "_")]:
            self._timers.pop(key).cancel()

        undo = self._undo.pop(name, None)
        if undo is not None:
            undo()

    def _stop_orbit_hook(self):
        if self._orbit is None:
            return
        self._orbit = None
        try:
            self.remove_hook("frame", self.handle_frame_orbit)
        except ValueError:
            pass

    def _drop_hooks(self):
        if self._ballet is not None:
            self._ballet = None
            self._unhook("frame", self.handle_frame_ballet)
        if self._replay is not None:
            self._replay = None
            self._unhook("frame", self.handle_frame_replay)
        self._stop_hits()
        self._stop_flow()

    def _arm_trace(self):
        for name in TRACED_EVENTS:
            if name in self._traced:
                continue
            self.add_hook(name, getattr(self, "handle_" + name))
            self._traced.append(name)

    def _disarm_trace(self):
        for name in list(self._traced):
            try:
                self.remove_hook(name, getattr(self, "handle_" + name))
            except ValueError:
                pass
            self._traced.remove(name)

    def _record(self, event, detail):
        self._counts[event] = self._counts.get(event, 0) + 1
        if event in self._qlx_showcaseQuietEvents:
            return
        self._recent.append(f"{event} {detail}")
        del self._recent[:-40]

    def _probes(self):
        def game():
            current = self.game
            if current is None:
                raise NotImplementedError("no game in progress")
            return f"{current.type_short} on {current.map}"

        def players():
            found = self.players()
            if not found:
                raise NotImplementedError("nobody connected")
            return f"{len(found)} connected"

        def database():
            try:
                driver = type(self.db).__name__
            except RuntimeError:
                raise NotImplementedError("no qlx_database configured")
            return f"{driver} ok"

        def maps():
            installed = minqlxtended.installed_maps()
            if not installed:
                raise NotImplementedError("the map scan found nothing; is qlx_mapinfoScan off?")
            return f"{len(installed)} maps"

        return (
            ("version", lambda: minqlxtended.__version__),
            ("uptime", lambda: str(minqlxtended.uptime()).split(".")[0]),
            ("level view", lambda: f"time={minqlxtended.level.time}"),
            ("match_state view", lambda: f"locked={list(minqlxtended.match_state.team_locked)}"),
            ("server view", lambda: f"state={minqlxtended.server.state}"),
            ("entities", lambda: f"{len(list(minqlxtended.entities()))} in use"),
            ("items", lambda: f"{len(list(minqlxtended.items()))} in bg_itemlist"),
            ("cvars", lambda: f"{len(list(minqlxtended.cvars()))} registered"),
            ("configstrings", lambda: f"{len(minqlxtended.configstring_variables(minqlxtended.CS_SERVERINFO))} serverinfo keys"),
            ("spawn points", lambda: f"{len(minqlxtended.spawn_points())} found"),
            ("reliable ring", lambda: f"backlog={minqlxtended.reliable_status().backlog}"),
            ("dispatchers", lambda: f"{len(minqlxtended.EVENT_DISPATCHERS)} registered"),
            ("commands", lambda: f"{len(minqlxtended.COMMANDS.commands)} registered"),
            ("custom votes", lambda: f"{len(minqlxtended.CUSTOM_VOTES.votes)} registered"),
            ("infostrings", lambda: str(minqlxtended.parse_infostring(minqlxtended.format_infostring({"a": "1"})))),
            ("map titles", lambda: str(minqlxtended.map_titles().title or "(unset)")),
            ("game", game),
            ("players", players),
            ("map scan", maps),
            ("database", database),
        )

    def _cleanup(self):
        """Everything this plugin changed, put back. Safe to call twice."""
        self._stop_orbit_hook()
        self._drop_hooks()

        for handle in self._timers.values():
            handle.cancel()
        self._timers.clear()

        for name in list(self._undo):
            undo = self._undo.pop(name)
            try:
                undo()
            except Exception:
                self.logger.exception("Showcase act %s failed to revert.", name)

        for owner in list(self._spawned):
            self._free_act(owner)

        self._restore_overrides()
        self._disarm_trace()
