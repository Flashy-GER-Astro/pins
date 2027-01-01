"""Offline checks with real NetworkManager keyfile parsing and no live network changes."""
import asyncio
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import uuid

from fastapi import BackgroundTasks, HTTPException
import mele
import wifi

CLIENT = dict(ssid="Stern:warte", password="example only", auto_connect=True)
DEVICE = "wlan1:wifi:unmanaged\nwlp2s0:wifi:disconnected"


class WifiTest(unittest.TestCase):
    def test_scan(self):
        with patch("wifi.nm", side_effect=[DEVICE, subprocess.TimeoutExpired("scan", 9),
                                           "32:1::Open\n87:36:WPA2:Stern\\:warte\n91:6:WPA2:"]):
            result = mele.scan_wifi()
            self.assertEqual([x["ssid"] for x in result], ["Stern:warte", "Open"])
            self.assertTrue(result[0]["encrypted"])
            self.assertFalse(result[1]["encrypted"])

    def test_adapter_and_password(self):
        with patch("wifi.nm", return_value=DEVICE):
            for invalid in (dict(client_interface="wlan1"), dict(password="short"),
                            dict(ssid="x\n[ipv4]"), dict(auto_connect="no"),
                            dict(priority=1000), dict(password="password\n")):
                with self.assertRaises(HTTPException) as exc:
                    mele.connect_wifi(CLIENT | invalid, BackgroundTasks())
                self.assertEqual(exc.exception.status_code, 400)
            with patch("wifi.SOCKET", "/nonexistent/pins-test"):
                with self.assertRaises(HTTPException) as exc:
                    mele.connect_wifi(CLIENT, BackgroundTasks())
                self.assertEqual(exc.exception.status_code, 403)

    def test_channels(self):
        with patch("wifi.run", side_effect=["wiphy 1", "* 2412 MHz [1]\n* 5180 MHz [36] (no IR)\n"
                                           "* 5200 MHz [40]\n* 5260 MHz [52] (radar detection)"]):
            self.assertEqual(wifi.channels("wlp2s0"), {"2.4GHz": [1], "5GHz": [40]})
        with patch("wifi.nm", side_effect=[DEVICE, "yes"]), patch("wifi.channels", return_value={"5GHz": [40]}):
            with self.assertRaises(ValueError):
                wifi.validate(dict(operation="settings", band="5GHz", channel=36, password="example only"))

    def test_profiles(self):
        with patch("wifi.nm", return_value=DEVICE):
            client = wifi.validate(dict(CLIENT, operation="connect"))
        content = wifi.profile(client, str(uuid.uuid4()))
        self.assertIn(b"ssid=Stern:warte", content)
        self.assertIn(b"psk=example only", content)
        self.assertNotIn(b"autoconnect=false", content)
        ap = dict(operation="settings", password="example only", band="2.4GHz", channel=6)
        content = wifi.profile(ap, str(uuid.uuid4()))
        for value in (b"ssid=PINS-MeLE", b"mode=ap", b"method=shared", b"band=bg",
                      b"channel=6", b"autoconnect=false", b"key-mgmt=wpa-psk"):
            self.assertIn(value, content)

    def test_job(self):
        with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_UNIX) as server, \
                patch("wifi.SOCKET", folder + "/wifi"), patch("wifi.nm", return_value=DEVICE):
            server.bind(wifi.SOCKET)
            server.listen(1)
            tasks = BackgroundTasks()
            job = mele.connect_wifi(CLIENT, tasks)
            self.assertEqual(job["status"], "running")
            with server.accept()[0] as peer:
                data = wifi.validate(json.loads(peer.recv(1024)))
                self.assertEqual(data["interface"], "wlp2s0")
                peer.sendall(b'{"status":"success"}')
            asyncio.run(tasks())
            final = mele.region_job(job["jobId"])
            self.assertEqual(final["status"], "success")
            self.assertNotIn(CLIENT["password"], str(final))

    def test_rollback(self):
        with tempfile.TemporaryDirectory() as folder, patch("wifi.AP", Path(folder) / "test.nmconnection"), \
                patch("wifi.nm", side_effect=["old", "PINS-MeLE", "", ""]), \
                patch("wifi.activate", side_effect=[subprocess.TimeoutExpired("up", 25), None]) as up:
            wifi.AP.write_bytes(b"old profile")
            with self.assertRaises(subprocess.TimeoutExpired):
                wifi.apply(dict(operation="settings", interface="wlp2s0", password="example only", band=None))
            self.assertEqual(wifi.AP.read_bytes(), b"old profile")
            self.assertEqual(wifi.AP.stat().st_mode & 0o777, 0o600)
            up.assert_called_with("uuid", "old", "wlp2s0")

    def test_modes(self):
        with tempfile.TemporaryDirectory() as folder, patch("wifi.MODE", Path(folder) / "mode"), \
                patch("wifi.AP", Path(folder) / "ap"), patch("wifi.run") as run, patch("wifi.nm", return_value="PINS-MeLE") as nm:
            wifi.AP.touch()
            wifi.apply(dict(interface="wlp2s0", operation="hotspot"))
            self.assertTrue(wifi.MODE.exists())
            wifi.apply(dict(interface="wlp2s0", operation="auto"))
            self.assertFalse(wifi.MODE.exists())
            run.assert_called_once_with("/usr/sbin/pins-mele", "fallback-on", "wlp2s0", timeout=20)
            nm.assert_called_with("device", "set", "wlp2s0", "autoconnect", "yes")


    def test_approved_hotspot(self):
        from threading import Thread
        import region
        import time

        with tempfile.TemporaryDirectory() as folder, patch("wifi.SOCKET", folder + "/wifi"), \
                patch("region.sys.stdin") as terminal, patch("region.select.select", return_value=([1], [], [])), \
                patch("region.os.chown"), patch("region.pwd.getpwnam"), patch("wifi.apply") as apply, \
                patch("wifi.nm", side_effect=[DEVICE, "yes", DEVICE, "yes"]):
            terminal.isatty.return_value = True
            terminal.readline.return_value = "ja"
            apply.return_value = {"appliedToActiveHotspot": False}
            thread = Thread(target=region.serve_once, args=(wifi.SOCKET, wifi.approve), daemon=True)
            thread.start()
            for _ in range(100):
                if Path(wifi.SOCKET).exists():
                    break
                time.sleep(.01)
            result = mele.save_hotspot(dict(password="example only", band="2.4GHz"))
            thread.join(2)
            self.assertEqual(result["status"], "success")
            self.assertNotIn("password", result)
            self.assertFalse(Path(wifi.SOCKET).exists())
            apply.assert_called_once()

    def test_http(self):
        from http.client import HTTPConnection
        from threading import Thread
        import time
        import uvicorn
        from app import auth

        with socket.socket() as listener, patch.object(auth, "API_TOKEN", "test-token"), \
                patch("wifi.nm", return_value=DEVICE), patch("wifi.scan", return_value=[]), \
                patch("wifi.SOCKET", "/nonexistent/pins-test"):
            listener.bind(("127.0.0.1", 0))
            server = uvicorn.Server(uvicorn.Config(mele.app, log_level="error", ws="none"))
            thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(.02)
                self.assertTrue(server.started)
                http = HTTPConnection(*listener.getsockname(), timeout=4)
                self.addCleanup(http.close)
                headers = {"Authorization": "Bearer test-token", "Content-Type": "application/json"}
                for method, path, body, expected in [
                    ("GET", "/wifi/scan", None, 200),
                    ("GET", "/wifi/interfaces", None, 200),
                    ("POST", "/wifi/connect", CLIENT, 403),
                    ("POST", "/wifi/connect", dict(CLIENT, password="bad"), 400),
                    ("PUT", "/wifi/mode", {"desiredMode": "bogus"}, 400),
                ]:
                    http.request(method, path, json.dumps(body), headers)
                    response = http.getresponse()
                    self.assertEqual(response.status, expected)
                    self.assertNotIn(CLIENT["password"], response.read().decode())
                http.request("GET", "/wifi/scan")
                response = http.getresponse()
                self.assertIn(response.status, (401, 403))
                response.read()
                http.request("OPTIONS", "/wifi/connect", headers={"Origin": "http://localhost:5000",
                             "Access-Control-Request-Method": "POST"})
                response = http.getresponse()
                self.assertEqual(response.status, 200)
                response.read()
            finally:
                server.should_exit = True
                thread.join(5)


if __name__ == "__main__":
    unittest.main()
