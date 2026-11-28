"""Preserve pager erase bytes for exact validation of ICX raw responses."""

from ansible_collections.community.network.plugins.terminal.icx import (
    TerminalModule as ICXTerminalModule,
)


class TerminalModule(ICXTerminalModule):
    ansi_re = [
        regex for regex in ICXTerminalModule.ansi_re if regex.pattern != b"\\x08."
    ]
