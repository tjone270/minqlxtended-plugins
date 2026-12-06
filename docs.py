# minqlxtended - Extends Quake Live's dedicated server with extra functionality and scripting.
# Copyright (C) 2015 Mino <mino@minomino.org>
# Copyright (C) 2024-2026 Thomas Jones <me@thomasjones.id.au>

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
import json
import re
import os.path
import time
from datetime import datetime
from html import escape
from os import linesep

FORMATS = {
    "markdown": "command_list.md",
    "twig": "command_list.twig",
    "jinja": "command_list.jinja",
}

# Twig and Jinja share the {% if %} syntax, so both get the same HTML; only the file name differs.
TEMPLATE_FORMATS = ("twig", "jinja")

# A template variable name such as "level" or "user.level"; nothing else is put into the template.
TEMPLATE_VARIABLE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")

REDIS_FORMAT = "redis"
REDIS_KEY = "minqlx:docs:commands:{}"

REFRESH_INTERVAL = 5

MARKDOWN_PREAMBLE = (
    "### Commands\n"
    "The command system is based on permission levels. A player will have a permission level\n"
    "of **0** by default. A player with level **1** can execute commands for level **1** and\n"
    "below. A level **2** player can execute level **2**, **1** and **0** commands, and so on.\n"
    "\n\n"
)

class docs(minqlxtended.Plugin):
    _qlx_docsFormat = minqlxtended.setting("qlx_docsFormat", "markdown")
    _qlx_docsLevelVariable = minqlxtended.setting("qlx_docsLevelVariable", "")

    def __init__(self):
        super().__init__()

        self._excluded = []  # The exclusions of the last !gendocs, kept for automatic publishes.
        self._published = None  # What the key was last written from, to spot a change.
        self._stale = False  # Set when a plugin goes away, to force the next publish.

        self.add_hook("unload", self.handle_unload)
        self.repeat(REFRESH_INTERVAL, self.refresh)

    def handle_unload(self, plugin):
        # The plugin's commands are still registered at this point, so leave it to the timer.
        self._stale = True

    def refresh(self):
        """Publish to the database if that is the format and the list has changed."""
        try:
            if self._qlx_docsFormat.lower() != REDIS_FORMAT:
                self._published = None  # Publish straight away if it is switched back on.
                self._stale = False
                return

            document = self.build_document(self._excluded)
            signature = (sorted(self.plugins), document["commands"], document["command_prefix"])
            if not self._stale and signature == self._published:
                return

            if self.publish(document) is not None:
                self._published = signature
                self._stale = False
        except Exception:
            self.logger.exception("Could not refresh the published command list.")

    @minqlxtended.command("gendocs", permission=5, usage="[excluded_plugins]")
    def cmd_gendocs(self, player, msg, channel):
        """Generate a command list based on currently loaded plugins, as Markdown, Twig or Jinja, or publish it to Redis."""
        wanted = self._qlx_docsFormat.lower()
        excluded = [name.lower() for name in msg[1:]] if len(msg) > 1 else []

        if wanted == REDIS_FORMAT:
            self._excluded = excluded
            self._published = None  # Let the timer take its bearings from this publish.
            key = self.publish(self.build_document(excluded))
            if key is None:
                channel.reply("^1The command list could not be published to Redis^7; see the server log.")
            else:
                channel.reply(f"^7Command list published to Redis key ^6{key}^7!")
            return

        filename = FORMATS.get(wanted)
        if filename is None:
            valid = ", ".join(sorted([*FORMATS, REDIS_FORMAT]))
            channel.reply(f"^1qlx_docsFormat^7 is ^3{self._qlx_docsFormat}^7; it has to be one of ^6{valid}^7.")
            return

        prefix = self.get_cvar("qlx_commandPrefix")
        commands = self.collect_commands(excluded)

        if wanted in TEMPLATE_FORMATS:
            variable = self._qlx_docsLevelVariable.strip()
            if variable and not TEMPLATE_VARIABLE.match(variable):
                channel.reply(f"^1qlx_docsLevelVariable^7 is ^3{variable}^7; it has to be a template variable name such as ^6user.level^7.")
                return
            out = self.render_template(commands, prefix, variable)
        else:
            out = self.render_markdown(commands, prefix)

        with open(os.path.join(self.get_cvar("fs_basepath"), filename), "w") as handle:
            handle.write(out)

        channel.reply(f"^7Command list generated as ^6{filename}^7!")

    def collect_commands(self, excluded):
        """Every registered command, grouped by the permission level it needs."""
        commands = {}
        for cmd in minqlxtended.COMMANDS.commands:
            if cmd.plugin.__class__.__name__ in excluded:  # Skip excluded plugins.
                continue

            permission = cmd.permission
            override = minqlxtended.get_cvar("qlx_perm_" + cmd.name)
            if override:
                permission = cmd._permission_cvar("qlx_perm_" + cmd.name, override, cmd.permission)

            commands.setdefault(permission, []).append(cmd)

        return commands

    def build_document(self, excluded):
        """The command list as the JSON-serialisable document the ``redis`` format stores."""
        entries = []
        for permission, cmds in self.collect_commands(excluded).items():
            for cmd in cmds:
                usage = cmd.usage.strip() if cmd.usage else None
                description = cmd.handler.__doc__.strip() if cmd.handler.__doc__ else None
                entries.append(
                    {
                        "name": cmd.name,
                        "aliases": list(cmd.aliases),
                        "plugin": cmd.plugin.__class__.__name__,
                        "permission": permission,
                        "prefix": bool(cmd.prefix),
                        "usage": usage or None,
                        "description": description or None,
                    }
                )

        entries.sort(key=lambda entry: (entry["permission"], entry["plugin"], entry["name"]))
        return {
            "generated_at": int(time.time()),
            "minqlxtended_version": minqlxtended.__version__,
            "command_prefix": self.get_cvar("qlx_commandPrefix"),
            "net_port": self.get_cvar("net_port", int),
            "commands": entries,
        }

    def publish(self, document):
        """Store *document* in the database. Returns the key, or None if the write failed."""
        try:
            key = REDIS_KEY.format(document["net_port"])
            self.db.set(key, json.dumps(document))
            return key
        except Exception:
            self.logger.exception("Could not publish the command list to the database.")
            return None

    def command_name(self, cmd, prefix):
        """The command as a player types it, and its aliases the same way."""
        name = prefix + cmd.name if cmd.prefix else cmd.name
        aliases = [prefix + alias if cmd.prefix else alias for alias in cmd.aliases]
        return name, aliases

    def render_template(self, commands, prefix, variable):
        """Plain HTML. With *variable* set, each permission level above 0 is wrapped in
        {% if <variable> >= <level> %}, so a visitor only sees the commands they can run."""
        out = f"<p><small><em>Last updated:</em> {datetime.now().replace(microsecond=0)}</small></p>\n"
        for perm in sorted(commands):
            conditional = bool(variable) and perm > 0
            if conditional:
                out += f"{{% if {variable} >= {perm} %}}\n"

            out += f"<h3>Permission level <strong>{perm}</strong></h3>\n"
            out += "<ul>\n"
            for cmd in sorted(commands[perm], key=lambda x: x.plugin.__class__.__name__):
                name, aliases = self.command_name(cmd, prefix)
                out += "  <li>\n"
                out += f"    <code>{escape(name)}</code>"
                if aliases:
                    out += " (alternatively " + ", ".join(f"<code>{escape(alias)}</code>" for alias in aliases) + ")"
                out += f" from plug-in <em>{escape(cmd.plugin.__class__.__name__)}</em>.\n"

                if cmd.handler.__doc__:
                    out += f"    <p>{escape(cmd.handler.__doc__.strip()).replace(linesep, '<br>')}</p>\n"

                if cmd.usage:
                    out += f"    <p><em>Usage</em>: <code>{escape(name)} {escape(cmd.usage.strip())}</code></p>\n"

                out += "  </li>\n"
            out += "</ul>\n"

            if conditional:
                out += "{% endif %}\n"

        out += f'<p><em>Automatically generated by <a href="https://github.com/tjone270/minqlxtended">minqlxtended {minqlxtended.__version__} (with plug-ins {minqlxtended.plugins_version()})</a>.</em></p>\n'
        return out

    def render_markdown(self, commands, prefix):
        """Markdown, for a wiki page or a README."""
        out = MARKDOWN_PREAMBLE
        out += f"*Last updated: {datetime.now().replace(microsecond=0)}*\n\n"
        for perm in sorted(commands):
            out += f"*   Permission level **{perm}**\n\n"
            for cmd in sorted(commands[perm], key=lambda x: x.plugin.__class__.__name__):
                name, aliases = self.command_name(cmd, prefix)
                out += f"    *   **`{name}`**"
                if aliases:
                    out += " (alternatively " + ", ".join(f"`{alias}`" for alias in aliases) + ")"
                out += f" from *{cmd.plugin.__class__.__name__}*\n\n"

                if cmd.handler.__doc__:
                    docstring = " ".join(cmd.handler.__doc__.split())
                    out += f"        {docstring}\n\n"

                # Usage
                if cmd.usage:
                    out += f"        *Usage*: `{name} {cmd.usage.strip()}`\n\n"

        out += f"*Automatically generated by [minqlxtended {minqlxtended.__version__} (with plug-ins {minqlxtended.plugins_version()})](https://github.com/tjone270/minqlxtended)*"
        return out
