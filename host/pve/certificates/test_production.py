from pathlib import Path
import unittest
from unittest.mock import patch

import production as p
import staging as s


class ProductionTests(unittest.TestCase):
    def baseline(self, **changes: object) -> dict:
        fields = {
            "config": {},
            "accounts": [],
            "plugins": p.STANDALONE,
            "custom_cert_exists": False,
            "custom_key_exists": False,
            "archives": p.STAGING_ARCHIVES,
            "interfaces_sha256": s.INTERFACES_SHA256,
            "cluster_cert_sha256": s.CLUSTER_CERT_SHA256,
            "sources": p.SOURCE_PINS,
        }
        fields.update(changes)
        return fields

    def test_exact_cleaned_history_is_accepted(self) -> None:
        p.cleaned_baseline(**self.baseline())

    def test_historical_archive_absence_rename_content_or_extra_rejects(self) -> None:
        for archives in (
            {},
            {"_deactivated_kcd-pve-staging_1": next(iter(p.STAGING_ARCHIVES.values()))},
            {next(iter(p.STAGING_ARCHIVES)): "a" * 64},
            {**p.STAGING_ARCHIVES, "_deactivated_foreign_0": "b" * 64},
        ):
            with self.subTest(archives=archives), self.assertRaises(s.Rejected):
                p.cleaned_baseline(**self.baseline(archives=archives))

    def test_live_object_or_public_config_rejects(self) -> None:
        for field, value in (
            ("config", {**s.DESIRED, "digest": "a" * 40}),
            ("accounts", [p.ACCOUNT]),
            ("plugins", {}),
            ("custom_cert_exists", True),
            ("custom_key_exists", True),
        ):
            with self.subTest(field=field), self.assertRaises(s.Rejected):
                p.cleaned_baseline(**self.baseline(**{field: value}))

    def test_host_or_source_drift_rejects(self) -> None:
        for field, value in (
            ("interfaces_sha256", "a" * 64),
            ("cluster_cert_sha256", "a" * 64),
            ("sources", {}),
        ):
            with self.subTest(field=field), self.assertRaises(s.Rejected):
                p.cleaned_baseline(**self.baseline(**{field: value}))

    def test_first_config_uses_production_without_inventing_digest(self) -> None:
        command = p.configure_command({}, {})
        self.assertIn(p.DESIRED["acme"], command)
        self.assertIn(p.DESIRED["acmedomain0"], command)
        self.assertNotIn("--digest", command)
        self.assertEqual(s.ACCOUNT, "kcd-pve-staging")

    def test_config_drift_or_unrelated_field_prevents_send(self) -> None:
        for actual in (
            {"description": "keep", "digest": "a" * 40},
            {"digest": "b" * 40},
        ):
            with self.assertRaises(s.Rejected):
                p.configure_command({}, actual)

    def test_empty_description_preserves_native_digest(self) -> None:
        actual = {"description": "", "digest": "a" * 40}
        self.assertEqual(
            p.configure_command(actual, actual)[-2:], ("--digest", "a" * 40)
        )

    def test_owned_restore_uses_real_digest_and_only_owned_deletions(self) -> None:
        actual = {**p.DESIRED, "description": "", "digest": "a" * 40}
        self.assertEqual(
            p.restore_command({}, actual, actual),
            (
                "pvenode",
                "config",
                "set",
                "--digest",
                "a" * 40,
                "--delete",
                "acme,acmedomain0",
            ),
        )

    def test_restore_rejects_staging_or_unrelated_drift(self) -> None:
        for fields in (s.DESIRED, {**p.DESIRED, "description": "foreign"}):
            actual = {**fields, "digest": "a" * 40}
            with self.assertRaises(s.Rejected):
                p.restore_command({}, actual, actual)

    def test_register_pins_production_directory_and_contact(self) -> None:
        self.assertEqual(
            p.native_command("register")[-4:],
            (
                p.ACCOUNT,
                p.operator_email(),
                "--directory",
                p.DIRECTORY,
            ),
        )

    def test_plugin_generator_uses_protected_file_interface(self) -> None:
        with self.assertRaises(s.Rejected):
            p.native_command("add-plugin")
        command = p.native_command(
            "add-plugin", data_file=Path("/run/pve-acme-production/cf.data")
        )
        self.assertEqual(command[5], p.PLUGIN)
        self.assertIn("--data", command)

    def test_renew_is_not_forced_and_unknown_operations_reject(self) -> None:
        self.assertEqual(
            p.native_command("renew"), ("pvenode", "acme", "cert", "renew")
        )
        for name in ("renew-staging", "save", "reboot"):
            with self.assertRaises(s.Rejected):
                p.native_command(name)

    def test_check_requires_host_root_before_any_read(self) -> None:
        with (
            patch.object(p.os, "geteuid", return_value=1000),
            patch.object(p.subprocess, "run") as run,
        ):
            with self.assertRaises(s.Rejected):
                p.check()
            run.assert_not_called()

    def test_normal_tls_proof_accepts_exact_leaf(self) -> None:
        p.tls_acceptance(
            normal_dns_tls_verified=True,
            exact_sans=(p.NAME,),
            key_match=True,
            installed_der_sha256="a" * 64,
            served_der_sha256="a" * 64,
            issuer="Let's Encrypt",
        )

    def test_untrusted_wrong_name_key_or_staging_leaf_rejects(self) -> None:
        fields = dict(
            normal_dns_tls_verified=True,
            exact_sans=(p.NAME,),
            key_match=True,
            installed_der_sha256="a" * 64,
            served_der_sha256="a" * 64,
            issuer="Let's Encrypt",
        )
        for key, value in (
            ("normal_dns_tls_verified", False),
            ("exact_sans", (p.NAME, "other")),
            ("key_match", False),
            ("served_der_sha256", "b" * 64),
            ("issuer", "(STAGING) CA"),
        ):
            with self.subTest(key=key), self.assertRaises(s.Rejected):
                p.tls_acceptance(**{**fields, key: value})

    def test_each_actual_renewal_or_delivered_alert_gap_rejects(self) -> None:
        fields = dict(
            daily_timer_active=True,
            pinned_native_renewal_path_verified=True,
            expiry_monitor_active=True,
            renewal_failure_notification_delivered=True,
            expiry_notification_delivered=True,
        )
        p.renewal_acceptance(**fields)
        for key in fields:
            with self.subTest(key=key), self.assertRaises(s.Rejected):
                p.renewal_acceptance(**{**fields, key: False})


if __name__ == "__main__":
    unittest.main()
