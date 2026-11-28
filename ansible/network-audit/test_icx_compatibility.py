"""Offline alias checks against source bytes observed in the pinned Brocade EE."""

import hashlib
import inspect
import os
from importlib import import_module
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from ansible.plugins.loader import (
    cliconf_loader,
    init_plugin_loader,
    terminal_loader,
)

init_plugin_loader()

icx = import_module("ansible_collections.community.network.plugins.cliconf.icx")
terminal_icx = import_module(
    "ansible_collections.community.network.plugins.terminal.icx"
)

HERE = Path(__file__).resolve().parent
# Observed in EE 7eb690b9bbac7dd602ad4eac7b1a537a1f3d8e54d6178e764b0e4df96813c2e2.
# Changing the EE or these vendor bytes requires revisiting the compatibility alias.
UPSTREAM_SHA256 = {
    "cliconf": "b000c3ef856d3cf30a3c1f20cc2af09ad13de00d04e7eb27d2ed65076486a9e0",
    "terminal": "25a7308654b4acb24bb8b72de9e1525bcccdbf9154fa6a6d93fe00d2518bd3a0",
}


class ICXCompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cliconf_loader.add_directory(str(HERE / "cliconf_plugins"))
        terminal_loader.add_directory(str(HERE / "terminal_plugins"))

    def alias(self):
        return cliconf_loader.get("homelab_icx", Mock())

    def test_pinned_upstream_sources_and_signature(self):
        for name, module in (("cliconf", icx), ("terminal", terminal_icx)):
            with self.subTest(plugin=name):
                assert module.__file__ is not None
                self.assertEqual(
                    hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest(),
                    UPSTREAM_SHA256[name],
                )
        self.assertEqual(
            str(inspect.signature(icx.Cliconf.get)),
            "(self, command=None, prompt=None, answer=None, sendonly=False, "
            "output=None, check_all=False)",
        )
        with self.assertRaises(TypeError):
            icx.Cliconf(Mock()).get(command="show version", newline=True)

    def test_alias_loader_resolution_and_terminal_inheritance(self):
        alias = self.alias()
        terminal = terminal_loader.get("homelab_icx", class_only=True)
        self.assertIsInstance(alias, icx.Cliconf)
        self.assertTrue(issubclass(terminal, terminal_icx.TerminalModule))
        self.assertEqual(
            Path(inspect.getfile(type(alias))).resolve(),
            HERE / "cliconf_plugins" / "homelab_icx.py",
        )
        self.assertEqual(
            Path(inspect.getfile(terminal)).resolve(),
            HERE / "terminal_plugins" / "homelab_icx.py",
        )
        self.assertEqual(terminal.__bases__, (terminal_icx.TerminalModule,))
        self.assertFalse(
            any(inspect.isfunction(value) for value in vars(terminal).values())
        )

    def test_terminal_preserves_backspaces_and_native_other_filters(self):
        terminal = terminal_loader.get("homelab_icx", class_only=True)
        self.assertEqual(
            terminal.ansi_re,
            [
                regex
                for regex in terminal_icx.TerminalModule.ansi_re
                if regex.pattern != b"\\x08."
            ],
        )
        self.assertEqual(
            len(terminal.ansi_re), len(terminal_icx.TerminalModule.ansi_re) - 1
        )
        raw = b"before\x08 \x08after\x1b[m"
        for regex in terminal.ansi_re:
            raw = regex.sub(b"", raw)
        self.assertEqual(raw, b"before\x08 \x08after")

    def test_alias_resolution_from_private_configuration(self):
        script = """
import inspect
from pathlib import Path
from ansible.plugins.loader import init_plugin_loader, cliconf_loader, terminal_loader
init_plugin_loader()
for loader in (cliconf_loader, terminal_loader):
    alias = loader.get("homelab_icx", class_only=True)
    print(Path(inspect.getfile(alias)).resolve())
"""
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "ansible.cfg"
            config.write_text(
                "[defaults]\n"
                f"cliconf_plugins = {HERE / 'cliconf_plugins'}\n"
                f"terminal_plugins = {HERE / 'terminal_plugins'}\n"
            )
            env = dict(os.environ)
            env.pop("ANSIBLE_CLICONF_PLUGINS", None)
            env.pop("ANSIBLE_TERMINAL_PLUGINS", None)
            env["ANSIBLE_CONFIG"] = str(config)
            result = subprocess.run(
                [sys.executable, "-c", script],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(
                result.stdout.splitlines(),
                [
                    str(HERE / "cliconf_plugins" / "homelab_icx.py"),
                    str(HERE / "terminal_plugins" / "homelab_icx.py"),
                ],
            )

    def test_forwarding_preserves_prompts_and_newline(self):
        alias = self.alias()
        prompts = ["Username:", "Password:"]
        answers = ["synthetic", "synthetic"]
        for newline in (True, False):
            with (
                self.subTest(newline=newline),
                patch.object(alias, "send_command", return_value="synthetic") as send,
            ):
                self.assertEqual(
                    alias.get(
                        command="enable",
                        prompt=prompts,
                        answer=answers,
                        sendonly=True,
                        check_all=True,
                        newline=newline,
                    ),
                    "synthetic",
                )
                send.assert_called_once_with(
                    command="enable",
                    prompt=prompts,
                    answer=answers,
                    sendonly=True,
                    check_all=True,
                    newline=newline,
                )

    def test_default_newline(self):
        alias = self.alias()
        with patch.object(alias, "send_command") as send:
            alias.get(command="show version")
            send.assert_called_once_with(
                command="show version",
                prompt=None,
                answer=None,
                sendonly=False,
                check_all=False,
                newline=True,
            )

    def test_unknown_arguments_rejected_without_send(self):
        alias = self.alias()
        with patch.object(alias, "send_command") as send:
            with self.assertRaises(TypeError):
                alias.get(command="show version", unsupported=True)
            send.assert_not_called()

    def test_upstream_validation_preserved(self):
        alias = self.alias()
        cases: tuple[dict[str, str], ...] = (
            {},
            {"command": ""},
            {"command": "show version", "output": "json"},
        )
        for kwargs in cases:
            with (
                self.subTest(kwargs=kwargs),
                patch.object(alias, "send_command") as send,
            ):
                with self.assertRaises(ValueError) as expected:
                    icx.Cliconf(Mock()).get(**kwargs)
                with self.assertRaises(ValueError) as actual:
                    alias.get(**kwargs)
                self.assertEqual(str(actual.exception), str(expected.exception))
                send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
