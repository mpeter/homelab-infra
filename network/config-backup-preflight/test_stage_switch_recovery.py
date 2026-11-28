"""Synthetic offline archive, private custody and real authenticated GPG tests."""

import gzip
import importlib.util
import importlib._bootstrap_external
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "staging", Path(__file__).with_name("stage-switch-recovery.py")
)
if spec is None or spec.loader is None:
    raise RuntimeError("stager unavailable")
staging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(staging)
backup = staging.backup
CONFIG = b"ver 08.0.30uT7f3\n!\nhostname synthetic\nusername root password synthetic-hash\nend\n"
HISTORICAL_CONFIG = CONFIG[:-4] + b"!" + b"x" * (1313 - len(CONFIG) - 2) + b"\nend\n"
CURRENT_CONFIG = CONFIG.replace(b"hostname synthetic", b"hostname synthetic-current")
VERSION = "SW: Version 08.0.30uT7f3\nUNIT 1: SL 1: ICX6610-48P POE 48-port Management Module\n The system : started=cold start\t \n"
SECRETS = {
    "historical_passphrase": b"synthetic-historical-key\n",
    "current_passphrase": b"synthetic-current-key\n",
}


def archive(
    files: list[tuple[str, bytes]],
    kind: bytes = tarfile.REGTYPE,
    pax: dict[str, str] | None = None,
) -> bytes:
    out = io.BytesIO()
    with tarfile.open(
        fileobj=out,
        mode="w",
        format=tarfile.PAX_FORMAT if pax is not None else tarfile.USTAR_FORMAT,
    ) as stream:
        for name, raw in files:
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            info.type = kind
            if pax is not None:
                info.pax_headers = pax
            if kind == tarfile.SYMTYPE:
                info.linkname = "elsewhere"
            stream.addfile(info, io.BytesIO(raw))
    return out.getvalue()


class StageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="stage-test-")
        self.parent = Path(self.temp.name)
        self.parent.chmod(0o700)
        self.manifest = b'{"synthetic": true}'
        self.manifest += b" " * (991 - len(self.manifest)) + b"\n"
        self.old_files = [
            (name, HISTORICAL_CONFIG) for name in staging.HISTORICAL_MEMBERS[:2]
        ] + [("manifest.json", self.manifest)]
        self.old = gzip.compress(
            archive(self.old_files, pax={"mtime": "1791288000.123456789"})
        )
        capture = json.dumps(
            [
                {"command": command, "stdout": response}
                for command, response in zip(
                    backup.capture.COMMANDS,
                    (VERSION, CURRENT_CONFIG.decode(), CURRENT_CONFIG.decode()),
                    strict=True,
                )
            ]
        ).encode()
        files = backup.contents(capture)
        self.current = backup.archive(
            {
                "manifest.json": backup.json_bytes(
                    backup.manifest(files, "2026-10-09T12:00:00-04:00", "operational")
                ),
                **files,
            }
        )
        self.patches = [
            patch.object(
                staging, "HISTORICAL_CONFIG", staging.digest(HISTORICAL_CONFIG)
            ),
            patch.object(
                staging,
                "HISTORICAL_PLAINTEXT",
                (len(self.old), staging.digest(self.old)),
            ),
            patch.object(staging, "CURRENT_CONFIG", staging.digest(CURRENT_CONFIG)),
            patch.object(staging, "HISTORICAL_MANIFEST", staging.digest(self.manifest)),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def inspect_historical(self, raw):
        with patch.object(
            staging, "HISTORICAL_PLAINTEXT", (len(raw), staging.digest(raw))
        ):
            return staging.historical(raw)

    def tearDown(self):
        self.temp.cleanup()

    def encrypt(self, raw: bytes, secret: bytes) -> Path:
        work = Path(tempfile.mkdtemp(prefix="fixture-", dir=self.parent))
        home = work / "gnupg"
        home.mkdir(mode=0o700)
        source = work / "source"
        backup.write_private(source, raw)
        envelope = work / "envelope.gpg"
        try:
            backup.gpg(home, work, secret, source, envelope, decrypt=False)
        finally:
            backup.kill_agent(home, work)
            shutil.rmtree(home)
            source.unlink()
        return envelope

    def fixtures(self, old: bytes | None = None, current: bytes | None = None):
        paths = (
            self.encrypt(
                self.old if old is None else old, SECRETS["historical_passphrase"]
            ),
            self.encrypt(
                self.current if current is None else current,
                SECRETS["current_passphrase"],
            ),
        )
        for name, path in zip(
            ("HISTORICAL_CIPHER", "CURRENT_CIPHER"), paths, strict=True
        ):
            raw = path.read_bytes()
            item = patch.object(staging, name, (len(raw), staging.digest(raw)))
            item.start()
            self.addCleanup(item.stop)
        return paths

    def assert_rejected(self, paths, secrets=None, phase=None, exception_type=None):
        previous = set(self.parent.glob("switch-recovery-*"))
        with self.assertRaises(staging.Rejected):
            staging.stage(self.parent, *paths, SECRETS if secrets is None else secrets)
        for runtime in self.parent.glob("switch-recovery-*"):
            self.assertFalse((runtime / "transfer-root").exists())
            self.assertFalse((runtime / "pending-transfer").exists())
            self.assertFalse((runtime / "receipt.json").exists())
            self.assertTrue((runtime / "failure.json").exists())
            self.assertFalse((runtime / "transient").exists())
            raw = (runtime / "failure.json").read_bytes()
            failure = json.loads(raw)
            self.assertEqual(
                set(failure),
                {
                    "schema",
                    "local_staging_verified",
                    "cleanup_failed",
                    "last_phase",
                    "exception_type",
                },
            )
            for secret in (
                *SECRETS.values(),
                CONFIG,
                CURRENT_CONFIG,
                b"private-error-detail",
            ):
                self.assertNotIn(secret.strip(), raw)
            if runtime not in previous:
                if phase is not None:
                    self.assertEqual(failure["last_phase"], phase)
                if exception_type is not None:
                    self.assertEqual(failure["exception_type"], exception_type)

    def legacy_variant(self, record=None, *, extension_type=tarfile.XHDTYPE):
        raw = bytearray(gzip.decompress(self.old))
        header = tarfile.TarInfo.frombuf(bytes(raw[:512]), "ascii", "strict")
        header.type = extension_type
        if record is not None:
            header.size = len(record)
            raw[512:1024] = record + b"\0" * (512 - len(record))
        raw[:512] = header.tobuf(format=tarfile.USTAR_FORMAT)
        return bytes(raw)

    def pax_record(self, value):
        length = len(value) + 2
        while True:
            raw = str(length).encode() + b" " + value
            if len(raw) == length:
                return raw
            length = len(raw)

    def test_observed_legacy_layout_accepts_only_metadata_mtime(self):
        files = staging.historical(self.old)
        self.assertEqual(files[staging.HISTORICAL_MEMBERS[0]], HISTORICAL_CONFIG)
        self.assertEqual(
            [len(files[name]) for name in staging.HISTORICAL_MEMBERS], [1313, 1313, 992]
        )
        with tarfile.open(
            fileobj=io.BytesIO(gzip.decompress(self.old)), mode="r:"
        ) as stream:
            self.assertEqual(
                [
                    (item.offset, item.offset_data, set(item.pax_headers))
                    for item in stream
                ],
                [
                    (0, 1536, {"mtime"}),
                    (3072, 4608, {"mtime"}),
                    (6144, 7680, {"mtime"}),
                ],
            )

    def test_legacy_plaintext_pin_rejects_drift_before_parser(self):
        with patch.object(
            staging, "historical_members", side_effect=AssertionError("must not parse")
        ) as parser:
            with self.assertRaises(staging.Rejected):
                staging.historical(self.old + b"tail")
            parser.assert_not_called()

    def test_legacy_unknown_override_duplicate_and_global_pax_rejected(self):
        values = [
            b"path=elsewhere\n",
            b"linkpath=elsewhere\n",
            b"uid=0\n",
            b"mtime=1\n" + b"mtime=2\n",
        ]
        for value in values:
            with self.subTest(value=value), self.assertRaises(staging.Rejected):
                self.inspect_historical(
                    gzip.compress(self.legacy_variant(self.pax_record(value)))
                )
        with self.assertRaises(staging.Rejected):
            self.inspect_historical(
                gzip.compress(self.legacy_variant(extension_type=tarfile.XGLTYPE))
            )

    def test_legacy_mtime_numeric_and_record_boundaries(self):
        for value in (
            b"-1",
            b"NaN",
            b"inf",
            b"1e9",
            b"4102444801",
            b"00000000000",
            b"1.1234567890",
            b"1.",
            b"1\npath=other",
        ):
            with self.subTest(value=value), self.assertRaises(staging.Rejected):
                self.inspect_historical(
                    gzip.compress(
                        self.legacy_variant(self.pax_record(b"mtime=" + value + b"\n"))
                    )
                )
        for record in (
            b"0 mtime=1\n",
            b"99 mtime=1\n",
            b"012 mtime=1\n",
            b"mtime=1\n",
            b"x" * 129,
        ):
            with self.subTest(record=record), self.assertRaises(staging.Rejected):
                self.inspect_historical(gzip.compress(self.legacy_variant(record)))
        for value in (b"0", b"4102444800.123456789"):
            self.inspect_historical(
                gzip.compress(
                    self.legacy_variant(self.pax_record(b"mtime=" + value + b"\n"))
                )
            )

    def test_legacy_headers_padding_links_duplicates_and_extra_rejected(self):
        original = gzip.decompress(self.old)
        variants = [
            original[:512],
            b"\0" * 512 + original[512:],
            original[:512] + b"\0" * 512 + original[1024:],
        ]
        for offset in (0, 1024):
            raw = bytearray(original)
            raw[offset] ^= 1
            variants.append(bytes(raw))
        raw = bytearray(original)
        raw[1000] = 1
        variants.append(bytes(raw))
        for name, kind, link in (
            ("../escape", tarfile.REGTYPE, ""),
            (staging.HISTORICAL_MEMBERS[1], tarfile.REGTYPE, ""),
            (staging.HISTORICAL_MEMBERS[0], tarfile.SYMTYPE, "other"),
            (staging.HISTORICAL_MEMBERS[0], tarfile.LNKTYPE, "other"),
        ):
            raw = bytearray(original)
            info = tarfile.TarInfo.frombuf(bytes(raw[1024:1536]), "ascii", "strict")
            info.name, info.type, info.linkname = name, kind, link
            raw[1024:1536] = info.tobuf(format=tarfile.USTAR_FORMAT)
            variants.append(bytes(raw))
        raw = bytearray(original)
        raw[8704:9216] = tarfile.TarInfo("extra").tobuf(format=tarfile.USTAR_FORMAT)
        variants.append(bytes(raw))
        for raw in variants:
            with self.subTest(size=len(raw)), self.assertRaises(staging.Rejected):
                self.inspect_historical(gzip.compress(raw))

    def test_extension_name_is_ignored_metadata_not_an_extraction_path(self):
        raw = bytearray(gzip.decompress(self.old))
        name = b"../ignored-metadata-\xff"
        raw[:100] = name + b"\0" * (100 - len(name))
        raw[148:156] = b" " * 8
        raw[148:156] = (f"{sum(raw[:512]):06o}\0 ").encode()
        files = self.inspect_historical(gzip.compress(raw))
        self.assertEqual(set(files), set(staging.HISTORICAL_MEMBERS))

    def test_current_layout_still_rejects_all_pax(self):
        files = staging.members(self.current, backup.MEMBERS)
        raw = archive(list(files.items()), pax={"mtime": "1791288000.123456789"})
        with self.assertRaises(staging.Rejected):
            staging.members(raw, backup.MEMBERS)
        with self.assertRaises(backup.Rejected):
            backup.inspect_archive(raw)

    def test_failure_phase_preserves_original_exception_without_details(self):
        paths = self.fixtures()
        for owner, function, phase in (
            (staging, "historical", "validate_historical"),
            (backup, "inspect_archive", "validate_current"),
        ):
            with (
                self.subTest(phase=phase),
                patch.object(
                    owner, function, side_effect=ValueError("private-error-detail")
                ),
            ):
                self.assert_rejected(paths, phase=phase, exception_type="ValueError")
        original = backup.write_private

        def fail_payload(path, raw):
            if path.parent.name == "pending-transfer":
                raise OSError("private-error-detail")
            original(path, raw)

        with patch.object(backup, "write_private", side_effect=fail_payload):
            self.assert_rejected(
                paths, phase="stage_payloads", exception_type="OSError"
            )

    def test_real_gpg_success_two_distinct_keys_exact_payloads_and_receipt(self):
        runtime = staging.stage(self.parent, *self.fixtures(), SECRETS)
        root = runtime / "transfer-root"
        self.assertEqual(
            set(path.name for path in root.iterdir()), set(staging.TRANSFER_MEMBERS)
        )
        for path in root.iterdir():
            self.assertEqual(
                path.read_bytes(),
                HISTORICAL_CONFIG
                if path.name == staging.TRANSFER_MEMBERS[0]
                else CURRENT_CONFIG,
            )
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.stat().st_nlink, 1)
        self.assertEqual(root.stat().st_mode & 0o777, 0o700)
        self.assertFalse((runtime / "transient").exists())
        receipt = json.loads((runtime / "receipt.json").read_bytes())
        self.assertTrue(receipt["local_staging_verified"])
        for name in (
            "restore_verified",
            "serving_verified",
            "write_admitted",
            "offhost_verified",
            "disconnected_verified",
            "task_7_2_complete",
        ):
            self.assertFalse(receipt[name])
        self.assertTrue((runtime / "historical-manifest.json").exists())

    def test_wrong_current_key_after_historical_success(self):
        secrets = dict(SECRETS, current_passphrase=b"wrong-key\n")
        self.assert_rejected(
            self.fixtures(), secrets, phase="decrypt_current", exception_type="Rejected"
        )

    def test_wrong_historical_key(self):
        self.assert_rejected(
            self.fixtures(),
            dict(SECRETS, historical_passphrase=b"wrong-key\n"),
            phase="decrypt_historical",
            exception_type="Rejected",
        )

    def test_authenticated_rejection_truncated_envelope_even_rebound_test_hash(self):
        paths = self.fixtures()
        paths[1].write_bytes(paths[1].read_bytes()[:-16])
        raw = paths[1].read_bytes()
        with patch.object(staging, "CURRENT_CIPHER", (len(raw), staging.digest(raw))):
            self.assert_rejected(paths)

    def test_cipher_drift(self):
        paths = self.fixtures()
        paths[0].write_bytes(paths[0].read_bytes() + b"drift")
        self.assert_rejected(paths)

    def test_source_drift(self):
        with patch.object(staging, "SOURCE_PINS", {"backup.py": "0" * 64}):
            with self.assertRaises(staging.Rejected):
                staging.unchanged_sources()

    def test_hardlinks_and_nonprivate_input(self):
        path = self.parent / "input"
        backup.write_private(path, b"synthetic")
        os.link(path, self.parent / "link")
        with self.assertRaises(staging.Rejected):
            staging.read_private(path)
        (self.parent / "link").unlink()
        path.chmod(0o644)
        with self.assertRaises(Exception):
            staging.read_private(path)

    def test_nonprivate_parent_and_checkout_rejected(self):
        self.parent.chmod(0o755)
        with self.assertRaises(Exception):
            staging.private_path(self.parent, directory=True)
        with self.assertRaises(Exception):
            staging.private_path(staging.CHECKOUT, directory=True)

    def test_credentials_bounded_duplicate_shape_and_control(self):
        valid = {name: value.decode().strip() for name, value in SECRETS.items()}
        self.assertEqual(
            staging.credentials(io.BytesIO(json.dumps(valid).encode())), SECRETS
        )
        for raw in (
            b"x" * 8193,
            b"{}",
            b'{"historical_passphrase":"a","historical_passphrase":"b","current_passphrase":"c"}',
            json.dumps(dict(valid, current_passphrase="bad\nkey")).encode(),
        ):
            with self.subTest(raw=raw[:50]), self.assertRaises(Exception):
                staging.credentials(io.BytesIO(raw))

    def test_historical_gzip_and_tar_boundaries(self):
        for raw in (
            self.old[:-1],
            self.old + b"trailing",
            self.old + gzip.compress(b"second"),
            gzip.compress(gzip.decompress(self.old) + b"X" * 512),
        ):
            with self.subTest(size=len(raw)), self.assertRaises(staging.Rejected):
                self.inspect_historical(raw)

    def test_gzip_expansion_bounded(self):
        with patch.object(staging, "LIMIT", 4096):
            with self.assertRaises(staging.Rejected):
                self.inspect_historical(gzip.compress(b"x" * 4097))

    def test_tar_traversal_duplicates_extra_links_crosslayout(self):
        variants = [
            self.old_files + [self.old_files[0]],
            self.old_files + [("extra", b"x")],
            [("../escape", CONFIG), *self.old_files[1:]],
            [("brocade-startup.cfg", CONFIG), *self.old_files[1:]],
        ]
        for files in variants:
            with (
                self.subTest(names=[name for name, _ in files]),
                self.assertRaises(staging.Rejected),
            ):
                self.inspect_historical(
                    gzip.compress(archive(files, pax={"mtime": "1791288000.123456789"}))
                )
        with self.assertRaises(staging.Rejected):
            self.inspect_historical(
                gzip.compress(
                    archive(
                        self.old_files,
                        tarfile.SYMTYPE,
                        pax={"mtime": "1791288000.123456789"},
                    )
                )
            )

    def test_pax_rejected(self):
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as stream:
            for name, raw in self.old_files:
                info = tarfile.TarInfo(name)
                info.size = len(raw)
                info.pax_headers = {"comment": "synthetic"}
                stream.addfile(info, io.BytesIO(raw))
        with self.assertRaises(staging.Rejected):
            self.inspect_historical(gzip.compress(out.getvalue()))

    def test_manifest_and_configuration_drift(self):
        for files in (
            self.old_files[:-1] + [("manifest.json", b"{}" + b" " * 990)],
            [(self.old_files[0][0], b"X" + HISTORICAL_CONFIG[1:]), *self.old_files[1:]],
        ):
            with self.assertRaises(staging.Rejected):
                self.inspect_historical(
                    gzip.compress(archive(files, pax={"mtime": "1791288000.123456789"}))
                )

    def test_wrong_current_layout_real_gpg(self):
        self.assert_rejected(
            self.fixtures(current=archive(self.old_files)),
            phase="validate_current",
            exception_type="Rejected",
        )

    def test_partial_promotion_failure_removes_payloads_and_receipt(self):
        paths = self.fixtures()
        with patch.object(
            staging, "promote", side_effect=OSError("synthetic promotion failure")
        ):
            self.assert_rejected(
                paths, phase="promote_transfer", exception_type="OSError"
            )

    def test_existing_destination_cannot_be_replaced(self):
        source = self.parent / "source"
        source.mkdir(mode=0o700)
        destination = self.parent / "destination"
        destination.mkdir(mode=0o700)
        with self.assertRaises(OSError):
            staging.promote(source, destination)
        self.assertTrue(source.is_dir())
        self.assertTrue(destination.is_dir())

    def test_cipher_swap_rejected_before_gpg(self):
        old, current = self.fixtures()
        with patch.object(
            backup, "gpg", side_effect=AssertionError("must not decrypt")
        ) as decrypt:
            self.assert_rejected(
                (current, old), phase="inputs", exception_type="Rejected"
            )
            decrypt.assert_not_called()

    def test_raced_destination_preserved_on_failed_promotion(self):
        paths = self.fixtures()
        original = staging.promote

        def race(source, destination):
            destination.mkdir(mode=0o700)
            backup.write_private(destination / "other-owner", b"preserve")
            original(source, destination)

        with patch.object(staging, "promote", side_effect=race):
            with self.assertRaises(staging.Rejected):
                staging.stage(self.parent, *paths, SECRETS)
        runtime = next(self.parent.glob("switch-recovery-*"))
        self.assertEqual(
            (runtime / "transfer-root/other-owner").read_bytes(), b"preserve"
        )
        self.assertFalse((runtime / "receipt.json").exists())
        self.assertFalse((runtime / "pending-transfer").exists())
        self.assertTrue((runtime / "failure.json").exists())

    def test_receipt_publication_failure_cleans_owned_transfer(self):
        paths = self.fixtures()
        original = staging.promote

        def failure(source, destination):
            if destination.name == "receipt.json":
                raise OSError("synthetic receipt publication failure")
            original(source, destination)

        with patch.object(staging, "promote", side_effect=failure):
            self.assert_rejected(
                paths, phase="publish_receipt", exception_type="OSError"
            )

    def test_interrupt_after_authenticated_plaintext_cleans_transients(self):
        paths = self.fixtures()
        original = backup.gpg

        def interrupted(*args, **kwargs):
            original(*args, **kwargs)
            raise KeyboardInterrupt()

        with patch.object(backup, "gpg", side_effect=interrupted):
            self.assert_rejected(paths)

    def test_sync_failure_cleans_payloads(self):
        paths = self.fixtures()
        with patch.object(
            staging, "sync_path", side_effect=OSError("synthetic fsync failure")
        ):
            self.assert_rejected(paths)

    def test_pinned_source_loader_ignores_matching_poisoned_bytecode(self):
        helpers = self.parent / "helpers"
        helpers.mkdir(mode=0o700)
        cache = helpers / "__pycache__"
        cache.mkdir(mode=0o700)
        for name in staging.SOURCE_PINS:
            path = helpers / name
            path.write_bytes((staging.HELPERS / name).read_bytes())
            info = path.stat()
            code = compile(
                "raise AssertionError('poisoned cache executed')", str(path), "exec"
            )
            poisoned = importlib._bootstrap_external._code_to_timestamp_pyc(
                code, int(info.st_mtime), info.st_size
            )
            Path(importlib.util.cache_from_source(str(path))).write_bytes(poisoned)
        normal_spec = importlib.util.spec_from_file_location(
            "poisoned_backup", helpers / "backup.py"
        )
        module = importlib.util.module_from_spec(normal_spec)
        with self.assertRaisesRegex(AssertionError, "poisoned cache"):
            normal_spec.loader.exec_module(module)
        with patch.object(staging, "HELPERS", helpers):
            bound_spec = staging.source_spec("source_backup", helpers / "backup.py")
            safe = importlib.util.module_from_spec(bound_spec)
            bound_spec.loader.exec_module(safe)
            metadata = safe.inspect_archive(self.current)
            self.assertEqual(metadata["snapshot_kind"], "operational")

    def test_persistent_agent_stop_failure_retains_route_but_not_plaintext(self):
        paths = self.fixtures()
        try:
            with patch.object(
                backup, "kill_agent", side_effect=OSError("synthetic pre-stop failure")
            ):
                with self.assertRaises(staging.Rejected):
                    staging.stage(self.parent, *paths, SECRETS)
            runtime = next(self.parent.glob("switch-recovery-*"))
            scratch = runtime / "transient"
            self.assertTrue(
                json.loads((runtime / "failure.json").read_bytes())["cleanup_failed"]
            )
            self.assertFalse((runtime / "transfer-root").exists())
            self.assertFalse((runtime / "pending-transfer").exists())
            self.assertFalse(list(scratch.glob("*/plaintext")))
            homes = [(home, home.parent) for home in scratch.glob("*/gnupg")]
            self.assertEqual(len(homes), 2)
        finally:
            for runtime in self.parent.glob("switch-recovery-*"):
                scratch = runtime / "transient"
                if scratch.exists():
                    homes = [(home, home.parent) for home in scratch.glob("*/gnupg")]
                    staging.cleanup(scratch, homes)
        self.assertFalse(scratch.exists())

    def test_cli_sigterm_after_real_decryption_cleans_and_restores_handler(self):
        driver = r"""
import io, json, os, signal, sys
sys.path.insert(0, sys.argv[1])
import test_stage_switch_recovery as fixture
case = fixture.StageTests()
case.setUp()
try:
    old, current = case.fixtures()
    staging = fixture.staging
    original = staging.backup.gpg
    def interrupted(*args, **kwargs):
        original(*args, **kwargs)
        os.kill(os.getpid(), signal.SIGTERM)
    staging.backup.gpg = interrupted
    previous = signal.getsignal(signal.SIGTERM)
    sys.argv = ['stage-switch-recovery.py', '--private-runtime', str(case.parent), '--historical-envelope', str(old), '--current-envelope', str(current)]
    sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps({name: secret.decode().strip() for name, secret in fixture.SECRETS.items()}).encode()))
    assert staging.main() == 2
    assert signal.getsignal(signal.SIGTERM) == previous
    runtime = next(case.parent.glob('switch-recovery-*'))
    assert (runtime / 'failure.json').exists()
    assert not (runtime / 'receipt.json').exists()
    assert not (runtime / 'transfer-root').exists()
    assert not (runtime / 'transient').exists()
finally:
    case.doCleanups()
    case.tearDown()
"""
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-W",
                "error",
                "-c",
                driver,
                str(Path(__file__).parent.resolve()),
            ],
            capture_output=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(result.stdout, b"")
        self.assertEqual(result.stderr, b"Private offline recovery staging rejected.\n")

    def test_cleanup_failure_prevents_promotion_and_records_failure(self):
        paths = self.fixtures()
        original = backup.kill_agent
        calls = 0

        def fail_once(home, runtime):
            nonlocal calls
            original(home, runtime)
            calls += 1
            if calls == 1:
                raise OSError("synthetic cleanup failure")

        with patch.object(backup, "kill_agent", side_effect=fail_once):
            self.assert_rejected(paths, phase="cleanup", exception_type="Rejected")
        runtime = next(self.parent.glob("switch-recovery-*"))
        self.assertTrue(
            json.loads((runtime / "failure.json").read_bytes())["cleanup_failed"]
        )


if __name__ == "__main__":
    unittest.main()
