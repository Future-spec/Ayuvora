from __future__ import annotations

import unittest

from backend.csv_encoding import CSVEncodingError, decode_csv_bytes


CSV = "area_id,area_name,date\nPUN01,José,2026-08-01\n"


class CSVEncodingTests(unittest.TestCase):
    def test_supported_encodings_decode_without_data_loss(self) -> None:
        for encoding in ("utf-8", "utf-8-sig", "cp1252", "utf-16", "utf-16-le", "utf-16-be"):
            with self.subTest(encoding=encoding):
                text, detected = decode_csv_bytes(CSV.encode(encoding), f"sample-{encoding}.csv")
                self.assertEqual(text, CSV)
                self.assertTrue(detected.startswith("utf-8") or detected in {"cp1252", "utf-16", "utf-16-le", "utf-16-be"})

    def test_windows_1252_special_character_is_preserved(self) -> None:
        text, detected = decode_csv_bytes("area_id,area_name\nPUN01,€\n".encode("cp1252"), "prices.csv")
        self.assertEqual(text, "area_id,area_name\nPUN01,€\n")
        self.assertEqual(detected, "cp1252")

    def test_malformed_csv_names_the_problematic_file(self) -> None:
        malformed = b"area_id,area_name\nPUN01,\"unterminated\n"
        with self.assertRaisesRegex(CSVEncodingError, r"clinic_reports\.csv"):
            decode_csv_bytes(malformed, "clinic_reports.csv")

    def test_invalid_bytes_name_the_problematic_file(self) -> None:
        with self.assertRaisesRegex(CSVEncodingError, r"weather_data\.csv"):
            decode_csv_bytes(b"\x81\x81\x81", "weather_data.csv")

    def test_archive_renamed_as_csv_names_the_problematic_file(self) -> None:
        with self.assertRaisesRegex(CSVEncodingError, r"clinic_reports\.csv.*ZIP/archive"):
            decode_csv_bytes(b"PK\x03\x04not-a-csv", "clinic_reports.csv")


if __name__ == "__main__":
    unittest.main()
