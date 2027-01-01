"""Exercise the installed service contract without changing the host."""
import asyncio
import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import BackgroundTasks, HTTPException
import mele
import region


class RegionTest(unittest.TestCase):
    def test_wizard(self):
        opts = mele.localization_options()
        self.assertIn("Europe/Berlin", opts["timezones"])
        self.assertIn("de_DE.UTF-8", opts["locales"])
        self.assertIn("C.UTF-8", opts["locales"])
        self.assertIn("DE", {c["code"] for c in opts["wifiCountries"]})
        self.assertIn("de", {k["code"] for k in opts["keyboardLayoutOptions"]})
        self.assertIn("de", opts["keyboardLayouts"])
        current = mele.localization()
        self.assertTrue(current["timezone"])
        self.assertTrue(current["locale"])
        self.assertTrue(current["keyboardLayout"])

    def test_invalid_values(self):
        for invalid in [{}, {"timezone": "../etc/passwd"}, {"wifiCountry": "ZZ"},
                        {"locale": "--purge"}, {"keyboardLayout": 'de"\nX=1'},
                        {"other": "de"}]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                region.validate(invalid)

    def test_confirmation_and_polling(self):
        zone = "UTC" if region.status()["timezone"] != "UTC" else "Europe/Berlin"
        request = mele.upstream.SystemLocalizationUpdateRequest(timezone=zone)
        with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as server:
            path = str(Path(tmp) / "region.sock")
            with patch.object(region, "SOCKET", path):
                with self.assertRaises(HTTPException) as failure:
                    mele.update_localization(request, BackgroundTasks())
                self.assertEqual(failure.exception.status_code, 403)
                server.bind(path)
                server.listen(1)
                for result in ("success", "failed"):
                    tasks = BackgroundTasks()
                    job = mele.update_localization(request, tasks)
                    self.assertEqual(job["status"], "running")
                    with server.accept()[0] as peer:
                        self.assertEqual(json.loads(peer.recv(1024)), {"timezone": zone})
                        peer.sendall(json.dumps({"status": result}).encode())
                    asyncio.run(tasks())
                    self.assertEqual(mele.region_job(job["jobId"])["status"], result)
        with self.assertRaises(HTTPException) as missing:
            mele.region_job("unknown")
        self.assertEqual(missing.exception.status_code, 404)

    def test_radio(self):
        with patch.object(region, "run", return_value="global\ncountry DE: DFS-ETSI\nphy#0\ncountry US:"):
            self.assertEqual(region.radio_country(), "DE")
        with patch.object(region, "run", return_value="global\ncountry 00: DFS-UNSET"):
            self.assertIsNone(region.radio_country())
        with tempfile.TemporaryDirectory() as tmp, patch.object(region, "COUNTRY", Path(tmp) / "country"):
            with patch.object(region, "has_radio", return_value=False), patch.object(region, "set_radio") as radio:
                region.apply({"wifiCountry": "DE"})
                radio.assert_not_called()
                self.assertEqual(region.status()["wifiCountry"], "DE")
            with patch.object(region, "has_radio", return_value=True), patch.object(region, "run") as run:
                run.side_effect = ["global\ncountry DE:", "", "global\ncountry US: DFS-FCC",
                                   "global\ncountry US: DFS-FCC"]
                region.apply({"wifiCountry": "US"})
                run.assert_any_call("iw", "reg", "set", "US")

    def test_driver_failure_restores_defaults(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(region, "COUNTRY", Path(tmp) / "country"), \
                patch.object(region, "KEYBOARD", Path(tmp) / "keyboard"), \
                patch.object(region, "has_radio", return_value=True), \
                patch.object(region, "radio_country", return_value="DE"), \
                patch.object(region, "set_radio", side_effect=[ValueError("rejected"), None]) as radio, \
                patch.object(region, "run") as run:
            region.KEYBOARD.write_text('XKBLAYOUT="us"\nXKBVARIANT="intl"\n')
            region.COUNTRY.write_text("DE\n")
            with self.assertRaisesRegex(ValueError, "rejected"):
                region.apply({"wifiCountry": "US", "keyboardLayout": "de"})
            self.assertEqual(region.COUNTRY.read_text(), "DE\n")
            self.assertEqual(region.KEYBOARD.read_text(), 'XKBLAYOUT="us"\nXKBVARIANT="intl"\n')
            radio.assert_called_with("DE")
            self.assertEqual(run.call_count, 2)


if __name__ == "__main__":
    unittest.main()
