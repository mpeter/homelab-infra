"""Hostile references and resumed deadlines fail closed without live calls."""

from datetime import datetime, timedelta, timezone
import unittest

from export_reference import Rejected, remaining_seconds, validate_reference

ORIGIN = "https://controller.example"
COLLECTION = "/redfish/v1/TaskService/Tasks/"
PATH = COLLECTION + "task_19-A.2"
NOW = datetime(2026, 10, 9, 12, tzinfo=timezone.utc)


class ReferenceTests(unittest.TestCase):
    def test_valid_references_normalize_to_literal_path(self):
        for reference, origin in (
            (PATH, ORIGIN),
            (ORIGIN + PATH, ORIGIN + "/"),
            ("https://CONTROLLER.EXAMPLE:443" + PATH, ORIGIN),
            ("https://controller.example" + PATH, ORIGIN + ":443"),
            ("https://192.0.2.10:8443" + PATH, "https://192.0.2.10:8443"),
            ("https://[2001:db8::1]" + PATH, "https://[2001:db8::1]:443"),
        ):
            with self.subTest(reference=reference, origin=origin):
                self.assertEqual(
                    validate_reference(reference, origin, COLLECTION), PATH
                )

    def test_hostile_reference_rejected(self):
        for reference in (
            "",
            " " + PATH,
            PATH + " ",
            "\n" + ORIGIN + PATH,
            ORIGIN + "\t" + PATH,
            PATH + "\r\n",
            PATH + "\x00",
            PATH + "é",
            PATH + "%2fother",
            COLLECTION + "%2e%2e",
            COLLECTION + "../other",
            COLLECTION + "..",
            COLLECTION + "...",
            COLLECTION + ".",
            COLLECTION + "",
            PATH + "/extra",
            PATH + "/",
            COLLECTION.rstrip("/") + "Other/task",
            "//controller.example" + PATH,
            "redfish/v1/TaskService/Tasks/task",
            COLLECTION + "a\\b",
            PATH + "?token=private",
            PATH + "#private",
            PATH + "?",
            PATH + "#",
            "http://controller.example" + PATH,
            "HTTPS://controller.example" + PATH,
            "https://foreign.example" + PATH,
            "https://controller.example:8443" + PATH,
            "https://user:private@controller.example" + PATH,
            "https://controller.example@foreign.example" + PATH,
            "https://controller.example:" + PATH,
            "https://controller.example:0" + PATH,
            "https://controller.example:65536" + PATH,
            "https://controller.example:invalid" + PATH,
            "https://[invalid]" + PATH,
            "https://controller.example./" + PATH.lstrip("/"),
            COLLECTION + "a" * 2048,
        ):
            with self.subTest(reference=reference):
                with self.assertRaises(Rejected) as caught:
                    validate_reference(reference, ORIGIN, COLLECTION)
                self.assertNotIn("private", str(caught.exception))
                self.assertIsNone(caught.exception.__cause__)

    def test_invalid_origins_rejected_even_for_relative_references(self):
        for origin in (
            "",
            "http://controller.example",
            "https://user:private@controller.example",
            ORIGIN + "/extra",
            ORIGIN + "?",
            ORIGIN + "#",
            "\t" + ORIGIN,
            ORIGIN + "\n",
            "https://controller.example\\foreign",
            "https://[2001:db8::1",
            "https://controller.example:",
        ):
            with self.subTest(origin=origin), self.assertRaises(Rejected):
                validate_reference(PATH, origin, COLLECTION)

    def test_collection_is_required_and_literal(self):
        with self.assertRaises(TypeError):
            validate_reference(PATH, ORIGIN)
        for collection in (
            "",
            "/redfish/v1/",
            COLLECTION.rstrip("/"),
            "/redfish/v1/Tasks/*/",
            "/redfish/v1/Tasks/[a-z]/",
            "/redfish/v1/../Tasks/",
            "/redfish/v1//Tasks/",
            "/redfish/v1/Tasks%2f/",
            "/other/Tasks/",
            ORIGIN + COLLECTION,
        ):
            with self.subTest(collection=collection), self.assertRaises(Rejected):
                validate_reference(PATH, ORIGIN, collection)
        custom = "/redfish/v1/FirmwareSpecific/Jobs/"
        self.assertEqual(
            validate_reference(custom + "19", ORIGIN, custom), custom + "19"
        )
        with self.assertRaises(Rejected):
            validate_reference(PATH, ORIGIN, custom)


class DeadlineTests(unittest.TestCase):
    def test_utc_formats_and_fractional_remaining(self):
        for suffix in ("Z", "+00:00"):
            self.assertEqual(
                remaining_seconds("2026-10-09T12:00:01.500000" + suffix, NOW), 1.5
            )

    def test_resume_uses_same_deadline_and_expires(self):
        persisted = "2026-10-09T12:00:30Z"
        self.assertEqual(remaining_seconds(persisted, NOW), 30)
        self.assertEqual(remaining_seconds(persisted, NOW + timedelta(seconds=20)), 10)
        for elapsed in (30, 31, 86400):
            with (
                self.subTest(elapsed=elapsed),
                self.assertRaisesRegex(Rejected, "expired"),
            ):
                remaining_seconds(persisted, NOW + timedelta(seconds=elapsed))

    def test_invalid_deadlines_fail_with_fixed_message(self):
        for deadline in (
            "",
            "private",
            "2026-10-09",
            "2026-10-09T12:01:00",
            "2026-10-09T12:01:00+01:00",
            "2026-10-09T12:01:00-00:00",
            "2026-10-09 12:01:00Z",
            "2026-02-30T12:01:00Z",
            "2026-10-09T12:01:00Z\n",
            "2026-10-09T24:00:00Z",
        ):
            with self.subTest(deadline=deadline):
                with self.assertRaisesRegex(Rejected, "^invalid UTC deadline input$"):
                    remaining_seconds(deadline, NOW)

    def test_now_must_be_aware_utc(self):
        for now in (
            NOW.replace(tzinfo=None),
            NOW.astimezone(timezone(timedelta(hours=1))),
        ):
            with self.subTest(now=now), self.assertRaises(Rejected):
                remaining_seconds("2026-10-09T12:01:00Z", now)

    def test_no_invented_maximum_ttl(self):
        self.assertGreater(remaining_seconds("2099-01-01T00:00:00Z", NOW), 0)
