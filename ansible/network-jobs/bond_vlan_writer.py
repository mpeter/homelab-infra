"""Two fixed, unsaved standby VLAN forms on the qualified Brocade transport.

The caller owns admission, shared exclusion, fresh observations, durable intent
and recovery. This module cannot save, retry, admit a change or recover it.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
import hashlib
from inspect import iscoroutine, iscoroutinefunction
from pathlib import Path
import re
from types import ModuleType
from typing import Any

TRANSPORT_SHA256 = "892dab2b7ab444a69f3858ac2a166661c5695f126a07a55e126d159c568fa503"
_TRANSPORT_PATH = Path(__file__).resolve().with_name("port_writer.py")
_TRANSPORT_BYTES = _TRANSPORT_PATH.read_bytes()
if hashlib.sha256(_TRANSPORT_BYTES).hexdigest() != TRANSPORT_SHA256:
    raise RuntimeError("standby VLAN transport dependency drift")
transport = ModuleType("standby_vlan_qualified_transport")
transport.__file__ = str(_TRANSPORT_PATH)
exec(compile(_TRANSPORT_BYTES, str(_TRANSPORT_PATH), "exec"), transport.__dict__)

VLAN_MODE = r"(?:SSH@)?headwater\(config-vlan-132\)#"
LEAVES = {
    "forward": "no untagged ethernet 1/2/6",
    "inverse": "untagged ethernet 1/2/6",
}
Rejected = transport.Rejected


def unchanged_sources() -> None:
    transport.unchanged_sources()
    source = Path(__file__).with_name("port_writer.py")
    if hashlib.sha256(source.read_bytes()).hexdigest() != TRANSPORT_SHA256:
        raise Rejected("standby VLAN transport drift")


def enter_vlan(console: Any) -> None:
    unchanged_sources()
    transport._syntax.transition(
        console, "configure terminal", transport._syntax.CONFIG
    )
    unchanged_sources()
    # VLAN 132 exists in the qualified baseline; no arbitrary scope is accepted.
    console.channel.sendall("vlan 132\r")
    response = transport._syntax.read_mode(console, VLAN_MODE)
    if re.fullmatch(r"vlan 132\n" + VLAN_MODE + r" *", response) is None:
        raise Rejected("standby VLAN scope echo boundary")


def exit_vlan(console: Any) -> None:
    transport._syntax.transition(console, "exit", transport._syntax.CONFIG)
    transport._syntax.transition(console, "exit", transport._syntax.EXEC)


class StandbyVlanWriter:
    """One fixed leaf per session, with synchronous durable intent before send."""

    def __init__(self, console: Any):
        self._console = console
        self._attempted = False
        self._closed = False

    def inspect_help(self) -> dict[str, str]:
        if self._closed or self._attempted:
            raise Rejected("standby VLAN session unavailable")
        enter_vlan(self._console)
        bodies = {}
        for leaf in LEAVES.values():
            unchanged_sources()
            command = leaf + " ?"
            self._console.channel.sendall(command)
            response = transport._syntax.read_mode(
                self._console, VLAN_MODE, retained=leaf
            )
            lines = response.strip().splitlines()
            if (
                len(lines) != 5
                or lines[0] not in (command, leaf)
                or lines[1:-1]
                != [
                    "  ethernet   Ethernet port",
                    "  to         To an end range",
                    "  <cr>",
                ]
            ):
                raise Rejected("standby VLAN help body drift")
            self._console.channel.sendall("\x03")
            cleared = transport._syntax.read_mode(
                self._console, VLAN_MODE, clearing=True
            )
            if re.fullmatch(r"(?:\^C)?\n" + VLAN_MODE + r" *", cleared) is None:
                raise Rejected("fresh empty standby VLAN prompt required")
            bodies[leaf] = "\n".join(lines[1:-1])
        exit_vlan(self._console)
        return bodies

    def change(self, direction: str, before_send: Callable[[], object]) -> None:
        if self._closed or self._attempted or direction not in LEAVES:
            raise Rejected("standby VLAN attempt boundary")
        if not callable(before_send) or iscoroutinefunction(before_send):
            raise Rejected("synchronous durable intent required")
        self._attempted = True
        enter_vlan(self._console)
        unchanged_sources()
        result = before_send()
        if result is not None:
            if iscoroutine(result):
                result.close()
            raise Rejected("durable intent must return None synchronously")
        unchanged_sources()
        command = LEAVES[direction]
        self._console.channel.sendall(command + "\r")
        response = transport._syntax.read_mode(self._console, VLAN_MODE)
        acknowledgement = (
            r"(?:Added untagged port\(s\) ethe 1/2/6 to port-vlan 132\.\n)?"
            if direction == "inverse"
            else ""
        )
        if (
            re.fullmatch(
                re.escape(command) + "\n" + acknowledgement + VLAN_MODE + r" *",
                response,
            )
            is None
        ):
            raise Rejected("standby VLAN leaf echo boundary")
        exit_vlan(self._console)


@contextmanager
def writer_session(
    pin: Path, runtime: Path, credential_provider: Callable[[], str]
) -> Iterator[StandbyVlanWriter]:
    unchanged_sources()
    with transport.writer_session(pin, runtime, credential_provider) as underlying:
        writer = StandbyVlanWriter(underlying._console)
        try:
            yield writer
        finally:
            writer._closed = True
