"""Exercise MeLE system operations without modifying the host."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import system_actions as actions


class SystemActionsTest(unittest.TestCase):
    def setUp(self):
        stage = tempfile.TemporaryDirectory()
        self.addCleanup(stage.cleanup)
        self.directory = Path(stage.name)
        self.swap = self.directory / "pins-swap"
        self.proc_swaps = self.directory / "swaps"
        self.proc_swaps.write_text("Filename Type Size Used Priority\n/dev/zram0 partition 1048576 0 100\n")
        for key, value in (("SWAP_FILE", self.swap), ("SWAPS", self.proc_swaps)):
            patcher = patch.object(actions, key, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_swap_status_distinguishes_mele_file_from_other_swap(self):
        self.swap.touch()
        with self.swap.open("wb") as stream:
            stream.truncate(2 * 1024 * actions.MIB)
        with self.proc_swaps.open("a") as stream:
            stream.write(f"{self.swap} file 2097148 0 -2\n")
        with patch.object(actions, "unit_enabled", return_value=True):
            status = actions.swap_status()
        self.assertEqual(status["configuredSizeMb"], 2048)
        self.assertEqual(status["activeFileSizeMb"], 2047)
        self.assertEqual(status["activeSwapSizeMb"], 3071)
        self.assertFalse(status["pendingReboot"])

    def test_swap_off_removes_only_the_mele_file(self):
        self.swap.touch()
        unrelated = self.directory / "ubuntu.swap"
        unrelated.touch()
        with patch.object(actions, "command") as command:
            actions.configure_swap(0)
        self.assertFalse(self.swap.exists())
        self.assertTrue(unrelated.exists())
        self.assertEqual([call.args[:2] for call in command.call_args_list],
                         [("systemctl", "stop"), ("systemctl", "disable")])

    def test_swap_resize_restores_old_file_if_activation_fails(self):
        self.swap.write_bytes(b"old swap")
        active = True
        starts = 0

        def fake_sizes():
            return (1, 1) if active else (0, 0)

        def fake_command(*arguments, **_):
            nonlocal active, starts
            if arguments[0] == "dd":
                destination = next(arg[3:] for arg in arguments if arg.startswith("of="))
                Path(destination).write_bytes(b"new swap")
            elif arguments[:2] == ("systemctl", "stop"):
                active = False
            elif arguments[:2] == ("systemctl", "start"):
                starts += 1
                if starts == 1:
                    raise subprocess.CalledProcessError(1, arguments)
                active = True

        with patch.object(actions, "unit_enabled", return_value=True), \
                patch.object(actions, "swap_sizes", side_effect=fake_sizes), \
                patch.object(actions, "command", side_effect=fake_command):
            with self.assertRaises(subprocess.CalledProcessError):
                actions.configure_swap(2)
        self.assertEqual(self.swap.read_bytes(), b"old swap")
        self.assertTrue(active)
        self.assertEqual(starts, 2)

    def test_swap_rejects_symlink_and_unexpected_size(self):
        unrelated = self.directory / "ubuntu.swap"
        unrelated.touch()
        self.swap.symlink_to(unrelated)
        with patch.object(actions, "command") as command:
            for value in (True, "2", 16, 0):
                with self.assertRaises(ValueError):
                    actions.configure_swap(value)
        command.assert_not_called()
        self.assertTrue(unrelated.exists())

    def test_clock_restores_ntp_after_a_failure_and_keeps_timezone(self):
        def time_command(*arguments, **_):
            if arguments[1] == "show":
                return subprocess.CompletedProcess(arguments, 0, stdout="yes\n")
            if arguments[1] == "set-time":
                raise subprocess.CalledProcessError(1, arguments)

        with patch.object(actions, "command", side_effect=time_command) as command:
            with self.assertRaises(subprocess.CalledProcessError):
                actions.synchronize_clock(1798841894)
        self.assertEqual([call.args for call in command.call_args_list], [
            ("timedatectl", "show", "--property=NTP", "--value"),
            ("timedatectl", "set-ntp", "false"),
            ("timedatectl", "set-time", "@1798841894"),
            ("timedatectl", "set-ntp", "true"),
        ])

    def test_power_actions_are_allowlisted_and_delayed(self):
        with patch.object(actions, "command") as command, patch.object(actions, "power_pending", return_value=False):
            with self.assertRaises(ValueError):
                actions.schedule_power("suspend")
            actions.schedule_power("shutdown")
        command.assert_called_once()
        self.assertIn("--on-active=4s", command.call_args.args)
        self.assertEqual(command.call_args.args[-3:], ("/usr/bin/systemctl", "--no-block", "poweroff"))

    def test_samba_password_is_sent_only_on_stdin(self):
        with patch.object(actions.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
            with self.assertRaises(ValueError):
                actions.configure_samba({"enabled": True, "directory": "", "password": "one\ntwo"})
            actions.configure_samba({"enabled": True, "directory": "", "password": "test-password"})
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], ["/usr/sbin/pins-mele", "samba-browser-on", ""])
        self.assertEqual(run.call_args.kwargs["input"], "test-password\n")


if __name__ == "__main__":
    unittest.main()
