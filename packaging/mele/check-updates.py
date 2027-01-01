"""Offline tests for the MeLE release contract; no package is built or installed."""
import hashlib
import io
import json
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import updates


def release(tag, ubuntu="24.04", *, preview=False, draft=False):
    return {
        "tag_name": tag,
        "prerelease": preview,
        "draft": draft,
        "assets": [
            {"name": "SHA256SUMS", "state": "uploaded"},
            {"name": f"pins-{tag[1:]}-ubuntu{ubuntu}-amd64.tar.gz", "state": "uploaded", "size": 37},
        ],
    }


class UpdatesTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.target = Path(scratch.name)
        self.state = self.target / "state"
        self.boot = self.target / "boot"
        self.boot.write_text("test-boot\n")
        for key, value in (("STATE", self.state), ("BOOT_ID", self.boot)):
            patcher = patch.object(updates, key, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_selects_numerically_newest_compatible_published_asset(self):
        items = [
            release("v1.9.4-x64"),
            release("v1.10.0-x64"),
            release("v2.0.0-x64", ubuntu="26.04"),
            release("v2.0.1-x64", draft=True),
            release("v2.0.2-x64", preview=True),
            release("v10.0.0-arm64"),
        ]
        with patch.object(updates, "releases", return_value=items) as fetch, \
                patch.object(updates, "host", return_value="24.04"), \
                patch.object(updates, "installed", return_value=("3.3.0.1069+42", "v1.9.4-x64")), \
                patch.object(Path, "is_file", return_value=True):
            stable = updates.check("stable")
            self.assertEqual(stable["candidate"]["tag"], "v1.10.0-x64")
            self.assertEqual(stable["current"]["version"], "3.3.0.1069+42")
            self.assertTrue(stable["updateAvailable"])
            self.assertEqual(updates.check("prerelease")["candidate"]["tag"], "v2.0.2-x64")
            self.assertIsNone(updates.check("manual")["candidate"])
            self.assertEqual(fetch.call_count, 2)

    def test_source_install_and_older_release_cannot_upgrade(self):
        with patch.object(updates, "host", return_value="24.04"), \
                patch.object(updates, "releases", return_value=[release("v1.1.0-x64")]), \
                patch.object(Path, "is_file", return_value=True), \
                patch.object(updates, "installed", return_value=("3.3.0.1069+42", None)) as installed:
            self.assertTrue(updates.check("stable")["manualRequired"])
            self.assertFalse(updates.check("stable")["updateAvailable"])
            installed.return_value = ("3.3.0.1069+42", "v1.2.0-x64")
            self.assertFalse(updates.check("stable")["updateAvailable"])
            with self.assertRaises(updates.UpdateError):
                updates.queue("v1.1.0-x64", "stable")

    def test_queue_is_idempotent_and_progress_survives_restart(self):
        with patch.object(updates, "host", return_value="24.04"), \
                patch.object(updates, "installed", return_value=("3.3.0.1069+42", "v1.1.0-x64")), \
                patch.object(Path, "is_file", return_value=True), \
                patch.object(updates.subprocess, "check_output", return_value="inactive\n"), \
                patch.object(updates.subprocess, "run") as launch:
            job = updates.queue("v1.2.0-x64", "stable")
            self.assertEqual(updates.queue("v1.2.0-x64", "stable")["jobId"], job["jobId"])
            with self.assertRaises(updates.UpdateError):
                updates.queue("v1.3.0-x64", "stable")
            launch.assert_called_once()
        updates.write_job(job, phase="downloading", bytesDownloaded=5, bytesTotal=10)
        latest = updates.public_job(updates.latest_job())
        self.assertEqual(latest["bytesDownloaded"], 5)
        self.assertNotIn("bootId", latest)
        self.assertEqual([entry["phase"] for entry in latest["history"]], ["queued", "downloading"])
        self.boot.write_text("different-boot")
        self.assertEqual(updates.latest_job()["status"], "failed")

    def test_download_rejects_bad_outer_checksum(self):
        self.state.mkdir()
        asset = updates.release_asset(release("v1.2.0-x64"), "stable", "24.04")
        data = b"x" * asset["bytes"]
        manifest = f"{'0' * 64}  {asset['archive']}\n".encode()
        with patch.object(updates, "github", side_effect=[io.BytesIO(manifest), io.BytesIO(data)]):
            with self.assertRaisesRegex(updates.UpdateError, "SHA-256"):
                updates.download(asset, self.target / "release.tar.gz", {})

    def test_worker_finishes_after_package_install_and_service_checks(self):
        self.state.mkdir()
        job = dict(jobId="test-job", tag="v1.2.0-x64", channel="stable", bootId="test-boot")
        updates.write_job(job, status="running", phase="queued")
        item = release(job["tag"])

        def fake_download(asset, path, active):
            path.touch()
            updates.write_job(active, phase="verifying", bytesDownloaded=asset["bytes"])

        def fake_install(_apt, packages, _env, active):
            self.assertEqual(packages, ["/verified/pins.deb"])
            updates.write_job(active, package="pins", installPercent=100)

        with patch.object(updates, "host", return_value="24.04"), \
                patch.object(updates, "installed", side_effect=[("3.3.0+1", "v1.1.0-x64"),
                                                               ("3.3.0+2", "v1.2.0-x64")]), \
                patch.object(updates, "github", return_value=io.BytesIO(json.dumps(item).encode())), \
                patch.object(updates, "download", side_effect=fake_download), \
                patch.object(updates, "unpack", return_value=["/verified/pins.deb"]), \
                patch.object(updates, "install_packages", side_effect=fake_install) as install, \
                patch.object(updates, "wait_services") as ready, \
                patch.object(updates.subprocess, "run") as command:
            updates.run()
        install.assert_called_once()
        ready.assert_called_once()
        self.assertIn(["systemctl", "restart", "pins.service"], [call.args[0] for call in command.call_args_list])
        latest = updates.latest_job()
        self.assertEqual(latest["status"], "success")
        self.assertEqual([entry["phase"] for entry in latest["history"]],
                         ["queued", "checking", "verifying", "installing", "restarting", "complete"])
        self.assertFalse(list(self.state.glob("bundle-*")))

    def test_reads_apt_progress_from_the_status_descriptor(self):
        self.state.mkdir()
        command = (
            "import os, sys; "
            "fd = int(sys.argv[2].rsplit('=', 1)[1]); "
            "os.write(fd, b'pmstatus:pins:25.5:unpacking\\npmstatus:pins:100:installed\\n')"
        )
        job = {"status": "running", "bootId": "test-boot"}
        updates.install_packages([sys.executable, "-c", command], ["/verified/pins.deb"], os.environ, job)
        self.assertEqual(updates.latest_job()["package"], "pins")
        self.assertEqual(updates.latest_job()["installPercent"], 100)

    def test_extracts_only_verified_debs_for_the_target(self):
        archive = self.target / "release.tar.gz"
        root = "pins-1.2.0-x64-ubuntu24.04-amd64"
        debs = {f"debs/{name}.deb": name.encode() for name in updates.PACKAGES}
        manifest = "".join(f"{hashlib.sha256(data).hexdigest()}  {path}\n" for path, data in debs.items())
        entries = {**debs, "packages.sha256": manifest.encode(), "target-os": b"ubuntu:24.04\n",
                   "install.sh": b"unused", "../../outside": b"outside"}
        with tarfile.open(archive, "w:gz") as bundle:
            for name, data in entries.items():
                entry = tarfile.TarInfo(f"{root}/{name}")
                entry.size = len(data)
                bundle.addfile(entry, io.BytesIO(data))

        def metadata(arguments, **_):
            return f"{Path(arguments[-1]).stem}\namd64\n"

        out = self.target / "out"
        out.mkdir()
        with patch.object(updates.subprocess, "check_output", side_effect=metadata):
            self.assertEqual(len(updates.unpack(archive, out, root, "24.04")), len(debs))
        self.assertFalse((out / "install.sh").exists())
        self.assertFalse((self.target / "outside").exists())

        wrong = self.target / "wrong"
        wrong.mkdir()
        with self.assertRaisesRegex(updates.UpdateError, "Ubuntu target"):
            updates.unpack(archive, wrong, root, "26.04")


if __name__ == "__main__":
    unittest.main()
