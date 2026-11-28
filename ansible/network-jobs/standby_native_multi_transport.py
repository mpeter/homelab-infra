"""Fixed standby two-tag transport; candidate VLAN20 acknowledgement grammar is not live qualified."""

import hashlib
from pathlib import Path
import re

import empty_vlan_transport as base
import port_writer
import standby_native_multi_plan as plan
import standby_native_transport as native

Rejected = port_writer.Rejected
EXECUTION_QUALIFIED = False
COMMANDS = plan.COMMANDS
_VLAN20 = r"(?:SSH@)?headwater\(config-vlan-20\)#"
MODES = (
    *native.MODES[:9],
    base._syntax.CONFIG,
    _VLAN20,
    _VLAN20,
    base._syntax.CONFIG,
    base._syntax.EXEC,
    base._syntax.CONFIG,
    _VLAN20,
    base._syntax.CONFIG,
    *native.MODES[9:],
)
_BASE = Path(__file__).resolve().parent
SOURCE_PATHS = {
    **native.SOURCE_PATHS,
    **{
        name: _BASE / (name + ".py")
        for name in (
            "standby_native_multi_plan",
            "standby_native_multi_observation",
            "standby_native_multi_transport",
            "standby_native_observation",
            "standby_native_membership",
            "bond_vlan_membership",
            "trunk_observation",
            "trunk_link_admission",
        )
    },
}
SOURCE_SHA256 = {
    name: hashlib.sha256(path.read_bytes()).hexdigest()
    for name, path in SOURCE_PATHS.items()
}


def unchanged_sources() -> None:
    native.unchanged_sources()
    if any(
        hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE_SHA256[name]
        for name, path in SOURCE_PATHS.items()
    ):
        raise Rejected("standby native multi source drift")


class StandbyNativeMultiTransport(base.EmptyVlanTransport):
    """Caller owns admission, intent, holds, audit, host checks and recovery."""

    _commands = COMMANDS
    _modes = MODES
    _capture_filename = "standby-native-multi-received.raw"

    def _unchanged_sources(self) -> None:
        unchanged_sources()

    def _validate_response(self, index: int, response: str) -> None:
        self._unchanged_sources()
        ack = {
            2: "Added tagged port(s) ethe 1/2/6 to port-vlan 10.",
            10: "Added tagged port(s) ethe 1/2/6 to port-vlan 20.",
            15: "Deleted tagged port(s) to port-vlan 20.",
            21: "Deleted tagged port(s) to port-vlan 10.",
        }.get(index)
        body = r"(?:" + re.escape(ack + "\n") + r")?" if ack else ""
        pattern = re.escape(COMMANDS[index] + "\n") + body + MODES[index + 1] + r" *"
        if re.fullmatch(pattern, response) is None:
            raise Rejected("standby native multi unknown command response")
        if ack and ack + "\n" in response:
            if re.fullmatch(pattern, self._console.raw.replace("\r\n", "\n")) is None:
                raise Rejected("standby native multi raw acknowledgement boundary")
