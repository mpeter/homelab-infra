"""Prepare a pinned memory-source client. Public network admission remains closed."""

import argparse
import base64
import binascii
import hashlib
import importlib.abc
import importlib.machinery
import importlib.util
import json
from dataclasses import dataclass
from types import ModuleType

OWNER_SOURCE_SHA256 = "43949de7b3e7e46588a786dec0a6c7f3a8d9291f18c3a9193f8e2afeef70731c"
RETAINED_SOURCE_ORIGIN = "qualification:retained-source"
MODULE_NAME = "qualification_retained_client"
MAX_ENVELOPE_BYTES = 65536
MAX_SOURCE_BYTES = 24576
ACTIONS = ("denied", "read_1024", "read_513", "missing", "traversal", "write")


class EnvelopeError(ValueError):
    """A fixed-stage envelope rejection, with no caller content disclosed."""


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise EnvelopeError("duplicate_key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise EnvelopeError("json_constant")


@dataclass(frozen=True, slots=True)
class _RetainedSourceLoader(importlib.abc.SourceLoader):
    source: bytes

    def __post_init__(self) -> None:
        if type(self.source) is not bytes or len(self.source) > MAX_SOURCE_BYTES:
            raise EnvelopeError("source_size_or_type")
        if hashlib.sha256(self.source).hexdigest() != OWNER_SOURCE_SHA256:
            raise EnvelopeError("source_digest")

    def get_filename(self, fullname: str) -> str:
        if fullname != MODULE_NAME:
            raise OSError("fixed module required")
        return RETAINED_SOURCE_ORIGIN

    def get_data(self, path: str) -> bytes:
        if path != RETAINED_SOURCE_ORIGIN:
            raise OSError("fixed retained source required")
        return self.source

    def exec_module(self, module: ModuleType) -> None:
        source = self.get_data(RETAINED_SOURCE_ORIGIN)
        # The origin/interface is a loading mode, not authenticity evidence.
        if (
            type(source) is not bytes
            or hashlib.sha256(source).hexdigest() != OWNER_SOURCE_SHA256
        ):
            raise EnvelopeError("source_digest")
        code = compile(source, RETAINED_SOURCE_ORIGIN, "exec", dont_inherit=True)
        exec(code, module.__dict__)
        if module.SOURCE_SHA256 != OWNER_SOURCE_SHA256:
            raise EnvelopeError("loaded_source_digest")


@dataclass(frozen=True, slots=True)
class PreparedClient:
    action: str
    client: ModuleType
    source_sha256: str


def prepare(raw: bytes) -> PreparedClient:
    """Validate and load only the owner's pinned bytes; never dispatch an action."""
    if type(raw) is not bytes or not raw or len(raw) > MAX_ENVELOPE_BYTES:
        raise EnvelopeError("envelope_size_or_type")
    try:
        document = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except EnvelopeError:
        raise
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise EnvelopeError("json") from error
    if type(document) is not dict or set(document) != {
        "version",
        "source_b64",
        "action",
    }:
        raise EnvelopeError("schema")
    if type(document["version"]) is not int or document["version"] != 1:
        raise EnvelopeError("version")
    action = document["action"]
    if type(action) is not str or action not in ACTIONS:
        raise EnvelopeError("action")
    encoded = document["source_b64"]
    if type(encoded) is not str or len(encoded) > 4 * ((MAX_SOURCE_BYTES + 2) // 3):
        raise EnvelopeError("source_encoding_size_or_type")
    try:
        source = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise EnvelopeError("source_encoding") from error
    if base64.b64encode(source).decode("ascii") != encoded:
        raise EnvelopeError("source_encoding_canonical")
    loader = _RetainedSourceLoader(source)
    spec = importlib.machinery.ModuleSpec(
        MODULE_NAME, loader, origin=RETAINED_SOURCE_ORIGIN
    )
    spec.has_location = False
    client = importlib.util.module_from_spec(spec)
    loader.exec_module(client)
    return PreparedClient(action, client, OWNER_SOURCE_SHA256)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--describe", action="store_true")
    args = parser.parse_args()
    if args.describe:
        print(
            json.dumps(
                {
                    "owner_source_sha256": OWNER_SOURCE_SHA256,
                    "schema": ["version", "source_b64", "action"],
                    "version": 1,
                    "actions": ACTIONS,
                    "max_envelope_bytes": MAX_ENVELOPE_BYTES,
                    "max_source_bytes": MAX_SOURCE_BYTES,
                    "mode": "preparation_only",
                    "network_admission": "closed",
                    "actual_lan_acceptance": False,
                    "device_acceptance": False,
                }
            )
        )
        return 0
    parser.error("public network admission is closed; preparation is owner-only")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
