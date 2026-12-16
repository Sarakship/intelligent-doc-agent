from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.storage import database


class StorageTests(TestCase):
    def test_application_creates_a_missing_data_directory(self):
        # Startup must create the directory before opening the database and rebuilding the index.
        with TemporaryDirectory() as folder:
            data = Path(folder, "new-library")
            with (
                patch.object(database, "DATA_DIR", data),
                patch.object(database, "UPLOAD_DIR", data / "uploads"),
                TestClient(app) as client,
            ):
                self.assertEqual(client.get("/api/documents").json(), [])
                self.assertTrue(database.path().is_file())
