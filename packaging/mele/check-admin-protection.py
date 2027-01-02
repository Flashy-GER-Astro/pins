"""Verify the admin policy and API without touching the installed rig settings."""
import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from fastapi import HTTPException, Response

import mele
import protection
import settings


class AdminProtectionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.code = "0123456789abcdef0123"
        self.admin = root / "admin"
        self.admin.write_text(self.code)
        self.policy = root / "admin-protection"
        self.address = str(root / "settings")
        for change in (
            patch.object(protection, "POLICY", self.policy),
            patch.object(protection, "ADMIN", self.admin),
            patch.object(mele, "SETTINGS_SOCKET", self.address),
            patch.object(settings, "LOCK", str(root / "lock")),
            patch.dict(os.environ, CREDENTIALS_DIRECTORY=str(root)),
        ):
            change.start()
            self.addCleanup(change.stop)

    def via_socket(self, function, *args):
        with socket.socket(socket.AF_UNIX) as server:
            server.bind(self.address)
            server.listen()
            server.settimeout(3)

            def serve_once():
                with server.accept()[0] as peer:
                    settings.serve(peer)

            thread = Thread(target=serve_once)
            thread.start()
            try:
                return function(*args)
            finally:
                thread.join(4)
                self.assertFalse(thread.is_alive())
                Path(self.address).unlink()

    def test_existing_or_malformed_policy_requires_the_code(self):
        self.assertTrue(protection.enabled())
        self.assertIsNone(mele.admin_socket(None))
        self.assertTrue(mele.admin_socket(self.code))
        self.policy.write_text("invalid\n")
        self.assertTrue(protection.enabled())
        with self.assertRaises(HTTPException) as denied:
            mele.admin_socket("incorrect")
        self.assertEqual(denied.exception.status_code, 403)

    def test_enable_reveals_code_only_on_the_transition_and_disable_verifies_it(self):
        self.policy.write_text("off\n")
        self.assertIs(mele.admin_socket(None), False)
        response = Response()
        saved = self.via_socket(mele.set_admin_protection, {"enabled": True}, response, None)
        self.assertEqual(saved, {"status": "success", "enabled": True, "adminCode": self.code})
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertTrue(protection.enabled())
        self.assertEqual(mele.admin_protection(Response()), {"enabled": True})

        duplicate = self.via_socket(mele.set_admin_protection, {"enabled": True}, Response(), None)
        self.assertEqual(duplicate, {"status": "success", "enabled": True})
        for code in (None, "incorrect"):
            with self.assertRaises(HTTPException) as denied:
                mele.set_admin_protection({"enabled": False}, Response(), code)
            self.assertEqual(denied.exception.status_code, 403)
            self.assertTrue(protection.enabled())

        disabled = self.via_socket(mele.set_admin_protection, {"enabled": False}, Response(), self.code)
        self.assertEqual(disabled, {"status": "success", "enabled": False})
        self.assertFalse(protection.enabled())

    def test_root_socket_rechecks_protection_before_changing_settings(self):
        self.policy.write_text("off\n")
        allowed = mele.admin_socket(None)

        with patch.object(settings.system_actions, "synchronize_clock", return_value={}) as change:
            job = self.via_socket(mele.set_clock, {"timestamp": 123}, allowed)
            self.assertEqual(job["status"], "success")
            change.assert_called_once_with(123)

            self.policy.write_text("on\n")
            with self.assertRaises(HTTPException) as denied:
                self.via_socket(mele.set_clock, {"timestamp": 456}, allowed)
            self.assertEqual(denied.exception.status_code, 403)
            change.assert_called_once()

if __name__ == "__main__":
    unittest.main()
