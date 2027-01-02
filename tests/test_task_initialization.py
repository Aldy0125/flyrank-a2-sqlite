import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import main


class TaskInitializationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db_path = Path(directory.name) / "tasks.db"
        path_patch = patch.object(main, "DB_PATH", self.db_path)
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)

    def test_new_database_is_seeded_only_once(self):
        main.init_db()
        first = self.client.get("/tasks").json()
        self.assertEqual(len(first), 3)
        main.init_db()
        self.assertEqual(self.client.get("/tasks").json(), first)

    def test_deleted_tasks_stay_deleted_after_initialization(self):
        main.init_db()
        for task in self.client.get("/tasks").json():
            self.assertEqual(self.client.delete(f"/tasks/{task['id']}").status_code, 204)

        self.assertEqual(self.client.get("/tasks").json(), [])
        main.init_db()
        self.assertEqual(self.client.get("/tasks").json(), [])

        response = self.client.post("/tasks", json={"title": "New task"})
        self.assertEqual(response.status_code, 201)
        main.init_db()
        self.assertEqual(self.client.get("/tasks").json(), [response.json()])

    def test_existing_empty_table_is_not_seeded(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    done BOOLEAN NOT NULL DEFAULT 0
                )
            """)
        main.init_db()
        self.assertEqual(self.client.get("/tasks").json(), [])

    def test_concurrent_initializations_seed_exactly_once(self):
        barrier = Barrier(4)

        def initialize():
            barrier.wait(timeout=5)
            main.init_db()

        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(initialize) for _ in range(4)]
            for future in futures:
                future.result(timeout=10)

        self.assertEqual(len(self.client.get("/tasks").json()), 3)

    def test_invalid_task_ids_return_400_without_touching_sqlite(self):
        main.init_db()
        before = self.client.get("/tasks").json()
        with TestClient(main.app, raise_server_exceptions=False) as client:
            for task_id in ("0", "-1", str(2**63), str(-2**63 - 1), "not-an-id"):
                url = f"/tasks/{task_id}"
                for method in ("GET", "PUT", "DELETE"):
                    with self.subTest(task_id=task_id, method=method):
                        kwargs = {"json": {"title": "changed", "done": True}} if method == "PUT" else {}
                        with patch.object(main, "get_connection") as connection:
                            response = client.request(method, url, **kwargs)
                            self.assertEqual(response.status_code, 400)
                            connection.assert_not_called()
        self.assertEqual(self.client.get("/tasks").json(), before)

    def test_valid_but_missing_task_id_returns_404(self):
        main.init_db()
        url = f"/tasks/{2**63 - 1}"
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.put(url, json={"title": "missing", "done": False}).status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_out_of_range_sqlite_integer_is_a_client_error(self):
        main.init_db()
        with TestClient(main.app, raise_server_exceptions=False) as client:
            url = f"/tasks/{2**63}"
            self.assertEqual(client.get(url).status_code, 400)
            self.assertEqual(client.put(url, json={"title": "changed", "done": True}).status_code, 400)
            self.assertEqual(client.delete(url).status_code, 400)
