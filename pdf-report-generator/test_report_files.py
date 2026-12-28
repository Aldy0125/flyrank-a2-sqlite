import importlib.util
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient


class TestReportFiles(unittest.TestCase):
    def setUp(self):
        # Import the API from a temporary location so its eager table setup
        # never opens the existing report.db in the project directory.
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        root = Path(self.temp_dir.name)
        source = Path(__file__).with_name("main.py")
        module_path = root / "main.py"
        shutil.copyfile(source, module_path)
        spec = importlib.util.spec_from_file_location("report_api_test", module_path)
        self.api = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.api)
        self.client = TestClient(self.api.app)
        self.addCleanup(self.client.close)

    def add_completed(self, path):
        with closing(sqlite3.connect(self.api.DB_PATH)) as conn:
            cursor = conn.execute(
                "INSERT INTO reports (path, created_at, status) VALUES (?, ?, 'completed')",
                (str(path), datetime.now().isoformat()),
            )
            conn.commit()
            return cursor.lastrowid

    def test_valid_pdf_is_reused_and_downloadable(self):
        path = self.api.REPORTS_DIR / "good.pdf"
        path.write_bytes(b"%PDF-1.7\nfixture\n%%EOF")
        report_id = self.add_completed(path)
        response = self.client.post("/reports")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], report_id)
        download = self.client.get(f"/reports/{report_id}/file")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.headers["content-type"], "application/pdf")
        self.assertEqual(download.content, path.read_bytes())

    def test_non_pdf_and_corrupt_pdf_are_not_downloadable(self):
        for name, content in (
            ("notes.txt", b"ordinary text"),
            ("disguised.txt", b"%PDF-1.7\nfixture"),
            ("broken.pdf", b"ordinary text"),
            ("empty.pdf", b""),
        ):
            with self.subTest(name=name):
                path = self.api.REPORTS_DIR / name
                path.write_bytes(content)
                report_id = self.add_completed(path)
                result = self.client.get(f"/reports/{report_id}/file")
                self.assertEqual(result.status_code, 404)

    def test_missing_file_and_directory_are_not_downloadable(self):
        missing = self.api.REPORTS_DIR / "missing.pdf"
        directory = self.api.REPORTS_DIR / "directory.pdf"
        directory.mkdir()
        for path in (missing, directory):
            with self.subTest(path=path.name):
                report_id = self.add_completed(path)
                self.assertEqual(self.client.get(f"/reports/{report_id}/file").status_code, 404)

    def test_outside_pdf_still_rejected(self):
        path = self.api.REPORTS_DIR.parent / "outside.pdf"
        path.write_bytes(b"%PDF-1.7\nfixture")
        report_id = self.add_completed(path)
        self.assertEqual(self.client.get(f"/reports/{report_id}/file").status_code, 404)

    def test_invalid_completed_file_is_not_reused(self):
        path = self.api.REPORTS_DIR / "broken.pdf"
        path.write_bytes(b"not a PDF")
        old_id = self.add_completed(path)

        def render(output):
            output.write_bytes(b"%PDF-1.7\nfixture")
            return output

        with patch.object(self.api, "render_report_pdf", side_effect=render):
            response = self.client.post("/reports")
        self.assertEqual(response.status_code, 202)
        new_id = response.json()["id"]
        self.assertNotEqual(new_id, old_id)
        self.assertEqual(self.client.get(f"/reports/{new_id}").json()["status"], "completed")

    def test_invalid_render_is_marked_failed(self):
        def render(output):
            output.write_bytes(b"not a PDF")
            return output

        with patch.object(self.api, "render_report_pdf", side_effect=render):
            response = self.client.post("/reports")
        report_id = response.json()["id"]
        self.assertEqual(self.client.get(f"/reports/{report_id}").json()["status"], "failed")
        self.assertEqual(self.client.get(f"/reports/{report_id}/file").status_code, 409)
        self.assertFalse((self.api.REPORTS_DIR / f"{report_id}.pdf").exists())


if __name__ == "__main__":
    unittest.main()
