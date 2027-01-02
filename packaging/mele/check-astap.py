"""Offline checks for the MeLE catalog, job and privilege boundaries."""
import asyncio
from collections import deque
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from fastapi import BackgroundTasks, HTTPException
import astap
import mele
import settings


class CatalogTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(astap, "DATA", self.root))
        stack.enter_context(patch.object(mele, "catalog_job", None))
        stack.enter_context(patch.object(mele, "jobs", deque(maxlen=32)))
        stack.enter_context(patch.object(settings, "LOCK", str(self.root / "lock")))

    def test_inventory(self):
        self.assertEqual(len(set(astap.names("D20"))), 1476)
        self.assertEqual(len(set(astap.names("G05"))), 290)
        self.assertEqual(astap.names("W08"), ["w08_0101.001"])
        self.assertFalse(any(c["installed"] for c in mele.catalogs(False)["packages"]))
        tile = self.root / astap.names("W08")[0]
        target = self.root / "original"
        tile.symlink_to(target)
        for size in (0, 1, astap.CATALOGS["W08"][1]):
            with target.open("wb") as file:
                file.truncate(size)
            entry, = mele.catalogs(False, "w08")["packages"]
            self.assertEqual(entry["installed"], size == astap.CATALOGS["W08"][1])
        self.assertEqual(mele.catalogs(True, "W08")["packages"], [])
        with self.assertRaises(FileExistsError):
            astap.preflight("W08")
        target.unlink()
        self.assertFalse(astap.inspect("W08", self.root)["installed"])

    def test_preflight_and_digest(self):
        with patch("astap.download") as download, patch("astap.shutil.disk_usage") as disk:
            disk.return_value.free = 1
            for code in ("D20", "../../file", "https://invalid", None):
                with self.assertRaises(ValueError):
                    astap.install(code, self.fail)
            download.assert_not_called()
        with patch("astap.subprocess.run") as extract, self.assertRaisesRegex(ValueError, "SHA-256"):
            astap.install("W08", lambda data: None, BytesIO(bytes(astap.CATALOGS["W08"][0])))
        extract.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_rollback(self):
        source, backup = self.root / "new", self.root / "old"
        source.mkdir()
        backup.mkdir()
        first, second = astap.names("D20")[:2]
        (self.root / first).symlink_to("missing")
        (source / first).write_bytes(b"replacement")
        (self.root / second).write_bytes(b"old")
        with self.assertRaises(ValueError):
            astap.publish("D20", source, backup)
        self.assertEqual((self.root / first).readlink(), Path("missing"))
        self.assertEqual((self.root / second).read_bytes(), b"old")

    def test_jobs(self):
        request = mele.upstream.AstapStarDatabaseInstallRequest(databaseId="d20")
        tasks = BackgroundTasks()
        with self.assertRaises(HTTPException) as denied:
            mele.install_catalog(request, tasks)
        self.assertEqual(denied.exception.status_code, 403)
        with self.assertRaises(HTTPException) as empty:
            mele.latest_job()
        self.assertEqual(empty.exception.status_code, 404)

        def simulate(code, report):
            self.assertEqual(code, "D20")
            report(dict(progressPhase="downloading", progressBytes=42))
            return dict(progressPhase="complete")

        address = str(self.root / "test.sock")
        with socket.socket(socket.AF_UNIX) as server, patch.object(mele, "SETTINGS_SOCKET", address):
            server.bind(address)
            server.listen()
            for failed in (False, True):
                job = mele.install_catalog(request, tasks, True)
                self.assertEqual(mele.latest_job(), job)
                self.assertEqual(mele.install_catalog(request, tasks, True), job)
                other = mele.upstream.AstapStarDatabaseInstallRequest(databaseId="G05")
                with self.assertRaises(HTTPException) as busy:
                    mele.install_catalog(other, tasks, True)
                self.assertEqual(busy.exception.status_code, 409)
                with server.accept()[0] as peer, patch("astap.install", side_effect=simulate):
                    if not failed:
                        settings.serve(peer)
                asyncio.run(tasks())
                tasks = BackgroundTasks()
                final = mele.region_job(job["jobId"])
                self.assertEqual(final["status"], "failed" if failed else "success")
                if not failed:
                    self.assertEqual(final["progressBytes"], 42)
                    self.assertEqual(final["progressPhase"], "complete")


if __name__ == "__main__":
    unittest.main()
