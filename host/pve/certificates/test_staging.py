from pathlib import Path
import unittest
import stat
from types import SimpleNamespace
from unittest.mock import patch

import staging as s


D = "a" * 40
H = "b" * 64


class ConfigTests(unittest.TestCase):
    def test_first_creation_has_no_invented_digest(self) -> None:
        self.assertNotIn("--digest", s.configure_command({}, {}))
        self.assertFalse(s.preview()["initial_absence_atomic_CAS"])

    def test_empty_existing_file_uses_its_real_digest_if_returned(self) -> None:
        self.assertEqual(
            s.configure_command({"digest": D}, {"digest": D})[-2:], ("--digest", D)
        )

    def test_any_initial_unrelated_field_rejects(self) -> None:
        with self.assertRaises(s.Rejected):
            s.configure_command(
                {"digest": D, "description": "keep"},
                {"digest": D, "description": "keep"},
            )

    def test_native_digest_and_complete_state_drift_reject(self) -> None:
        for current in ({"digest": "c" * 40}, {"digest": D, "description": "new"}):
            with self.subTest(current=current), self.assertRaises(s.Rejected):
                s.config_guard({"digest": D}, current)
        for current in ({"digest": "bad"}, {"description": "missing digest"}):
            with self.assertRaises(s.Rejected):
                s.config_guard(current, current)

    def test_restore_preserves_every_original_field(self) -> None:
        before = {
            "description": "keep",
            "wakeonlan": "01:02:03:04:05:06",
            "digest": "c" * 40,
        }
        own = {**s.logical_config(before), **s.DESIRED, "digest": D}
        command = s.restore_command(before, own, own)
        self.assertIn("keep", command)
        self.assertIn("01:02:03:04:05:06", command)
        self.assertEqual(command[-2:], ("--delete", "acme,acmedomain0"))
        self.assertIn(D, command)
        self.assertNotIn(before["digest"], command)

    def test_restore_rejects_extra_field_and_wrong_domain(self) -> None:
        for fields in (
            {**s.DESIRED, "description": "drift"},
            {**s.DESIRED, "acmedomain0": "other.example"},
        ):
            own = {**fields, "digest": D}
            with self.assertRaises(s.Rejected):
                s.restore_command({}, own, own)

    def test_immediate_drift_prevents_send(self) -> None:
        sent: list[tuple[str, ...]] = []
        with self.assertRaises(s.Rejected):
            s.guarded_config_apply(
                {}, lambda: {"description": "race", "digest": D}, sent.append
            )
        self.assertEqual(sent, [])

    def test_config_readback_mismatch_not_success(self) -> None:
        reads = iter([{}, {"digest": D, "description": "race"}])
        sent: list[tuple[str, ...]] = []
        with self.assertRaises(s.Rejected):
            s.guarded_config_apply({}, lambda: next(reads), sent.append)
        self.assertEqual(len(sent), 1)

    def test_successful_native_apply_and_logical_empty_rollback(self) -> None:
        own = {**s.DESIRED, "digest": D}
        reads = iter([{}, own])
        sent: list[tuple[str, ...]] = []
        self.assertEqual(
            s.guarded_config_apply({}, lambda: next(reads), sent.append), own
        )
        reads = iter([own, {}])
        self.assertEqual(
            s.guarded_config_apply(own, lambda: next(reads), sent.append, original={}),
            {},
        )
        self.assertEqual(len(sent), 2)

    def test_native_empty_description_readback_and_rollback(self) -> None:
        own = {**s.DESIRED, "description": "", "digest": D}
        reads = iter([{}, own])
        sent: list[tuple[str, ...]] = []
        self.assertEqual(
            s.guarded_config_apply({}, lambda: next(reads), sent.append), own
        )
        self.assertEqual(
            s.restore_command({}, own, own)[-2:],
            ("--delete", "acme,acmedomain0"),
        )
        self.assertEqual(len(sent), 1)

    def test_description_normalization_preserves_content_and_raw_guard(self) -> None:
        self.assertEqual(s.logical_config({"description": "", "digest": D}), {})
        for description in ("keep", " ", "\n"):
            self.assertEqual(
                s.logical_config({"description": description}),
                {"description": description},
            )
        self.assertEqual(s.logical_config({"other": ""}), {"other": ""})
        with self.assertRaises(s.Rejected):
            s.config_guard({"digest": D}, {"description": "", "digest": D})

    def test_send_failure_never_retries_or_inverse(self) -> None:
        sent: list[tuple[str, ...]] = []

        def fail(command: tuple[str, ...]) -> None:
            sent.append(command)
            raise s.Rejected("native failure")

        with self.assertRaises(s.Rejected):
            s.guarded_config_apply({}, lambda: {}, fail)
        self.assertEqual(len(sent), 1)


class OwnershipTests(unittest.TestCase):
    def test_baseline_exact_host_and_no_existing_objects(self) -> None:
        kwargs = dict(
            config={},
            accounts=[],
            plugin_exists=False,
            custom_cert_exists=False,
            interfaces_sha256="2e0adf7db47cdd766f5617423491408de0f0807f1f0d687deae1c092acdd90e9",
            cluster_cert_sha256=s.CLUSTER_CERT_SHA256,
            sources=s.SOURCE_PINS,
        )
        s.public_baseline(**kwargs)
        for key, value in (
            ("accounts", ["other"]),
            ("plugin_exists", True),
            ("custom_cert_exists", True),
            ("interfaces_sha256", H),
            (
                "interfaces_sha256",
                "f093d674c3b5eda50e9fd13f17854f72d4d26ad8db29b16ac6a2790614552b5c",
            ),
            ("sources", {}),
        ):
            with self.subTest(key=key), self.assertRaises(s.Rejected):
                s.public_baseline(**{**kwargs, key: value})

    def test_delete_only_exact_task_owned_leaf(self) -> None:
        kwargs = dict(
            original_absent=True,
            owned_leaf=H,
            current_leaf=H,
            cluster_cert_sha256=s.CLUSTER_CERT_SHA256,
        )
        self.assertEqual(s.owned_delete(**kwargs), ("pvenode", "cert", "delete", "1"))
        for key, value in (
            ("original_absent", False),
            ("current_leaf", "c" * 64),
            ("owned_leaf", ""),
            ("cluster_cert_sha256", H),
        ):
            with self.subTest(key=key), self.assertRaises(s.Rejected):
                s.owned_delete(**{**kwargs, key: value})

    def test_removal_requires_snapshot_full_restore_and_exact_objects(self) -> None:
        kwargs = dict(
            restored={},
            before={},
            encrypted_snapshot_verified=True,
            owned_plugin_hash=H,
            current_plugin_hash=H,
            owned_account=s.ACCOUNT,
            current_accounts=[s.ACCOUNT],
            custom_cert_exists=False,
        )
        commands = s.remove_objects(**kwargs)
        self.assertEqual(commands[1], s.native_command("deactivate-owned-account"))
        for key, value in (
            ("encrypted_snapshot_verified", False),
            ("restored", {"acme": "other"}),
            ("current_accounts", [s.ACCOUNT, "other"]),
            ("current_plugin_hash", "c" * 64),
            ("custom_cert_exists", True),
        ):
            with self.subTest(key=key), self.assertRaises(s.Rejected):
                s.remove_objects(**{**kwargs, key: value})

    def test_fixed_scope_never_production_or_generated_cert_write(self) -> None:
        text = str(s.preview())
        self.assertIn("acme-staging-v02", text)
        self.assertNotIn("pve-ssl", text)
        self.assertNotIn("cert', 'set", text)
        with self.assertRaises(s.Rejected):
            s.native_command("production")

    def test_plugin_uses_file_not_token_argument(self) -> None:
        command = s.native_command("add-plugin", data_file=Path("/run/private/cf.data"))
        self.assertEqual(command[9], "/run/private/cf.data")
        self.assertNotIn("CF_Token", str(command))

    def test_registration_requires_real_terms_tty(self) -> None:
        with (
            patch("staging.os.isatty", return_value=False),
            patch("staging.subprocess.run") as run,
        ):
            with self.assertRaises(s.Rejected):
                s.run_native(s.native_command("register"))
            run.assert_not_called()

    def test_non_run_token_path_is_rejected_without_read(self) -> None:
        with patch("staging.os.geteuid", return_value=0):
            with self.assertRaises(s.Rejected):
                s.token_file(Path("/tmp/token"))


class InputTests(unittest.TestCase):
    def validate(self, data: bytes, *, mode: int = 0o600, links: int = 1) -> None:
        metadata = SimpleNamespace(
            st_mode=stat.S_IFREG | mode, st_uid=0, st_nlink=links, st_size=len(data)
        )
        directory = SimpleNamespace(st_uid=0, st_mode=stat.S_IFDIR | 0o700)
        with (
            patch("staging.os.geteuid", return_value=0),
            patch("staging.Path.is_symlink", return_value=False),
            patch("staging.Path.stat", return_value=directory),
            patch("staging.os.open", return_value=7),
            patch("staging.os.fstat", return_value=metadata),
            patch("staging.os.read", return_value=data),
            patch("staging.os.close"),
        ):
            s.token_file(Path("/run/pve-acme-staging/cf.data"))

    def test_token_branch_accepts_exact_fields(self) -> None:
        self.validate(
            b"CF_Token=private-test-only\nCF_Account_ID="
            + b"a" * 32
            + b"\nCF_Zone_ID="
            + b"b" * 32
            + b"\n"
        )

    def test_global_key_unknown_duplicate_and_empty_reject(self) -> None:
        base = (
            b"CF_Token=private-test-only\nCF_Account_ID="
            + b"a" * 32
            + b"\nCF_Zone_ID="
            + b"b" * 32
            + b"\n"
        )
        for data in (
            base + b"CF_Key=global\n",
            base + b"CF_Token=duplicate\n",
            base.replace(b"private-test-only", b""),
            base.replace(b"b" * 32, b"wrong-zone"),
        ):
            with self.subTest(data_length=len(data)), self.assertRaises(s.Rejected):
                self.validate(data)

    def test_world_readable_and_linked_token_reject(self) -> None:
        for mode, links in ((0o644, 1), (0o600, 2)):
            with self.subTest(mode=mode, links=links), self.assertRaises(s.Rejected):
                self.validate(b"not-secret", mode=mode, links=links)

    def test_read_config_rejects_bad_json_and_missing_digest(self) -> None:
        for data in (b"not json", b"[]", b'{"description":"unexpected"}'):
            result = SimpleNamespace(stdout=data)
            with (
                patch("staging.subprocess.run", return_value=result),
                self.assertRaises(s.Rejected),
            ):
                s.read_config()

    def test_native_failure_does_not_expose_stderr(self) -> None:
        result = SimpleNamespace(returncode=1, stdout=b"", stderr=b"private-test-only")
        with patch("staging.subprocess.run", return_value=result):
            with self.assertRaises(s.Rejected) as raised:
                s.run_native(s.native_command("order"))
        self.assertNotIn("private-test-only", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
