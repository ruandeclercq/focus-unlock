import io
import unittest
from datetime import datetime, timedelta
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

import focus_unlock as tracker


class TrackerTests(unittest.TestCase):
    def test_short_rest_preserves_work_and_reminders(self):
        timer = tracker.ReminderTimer()
        self.assertFalse(timer.update("Working", 0, 0))
        self.assertTrue(timer.update("Working", 2400, 2400))
        self.assertFalse(timer.update("Resting", 2430, 2430))
        self.assertFalse(timer.update("Working", 2431, 2431))
        self.assertTrue(timer.update("Working", 2461, 2461))

    def test_five_minute_rest_resets_timer(self):
        timer = tracker.ReminderTimer()
        timer.update("Working", 0, 0)
        self.assertTrue(timer.update("Working", 2400, 2400))
        timer.update("Resting", 2401, 2401)
        self.assertFalse(timer.update("Working", 2701, 2701))
        self.assertFalse(timer.update("Working", 5100, 5100))
        self.assertTrue(timer.update("Working", 5101, 5101))

    def test_unknown_state_does_not_complete_a_rest(self):
        timer = tracker.ReminderTimer()
        timer.update("Working", 0, 0)
        self.assertTrue(timer.update("Working", 2400, 2400))
        timer.update("Resting", 2400, 2400)
        timer.update("Unknown", 2500, 2500)
        timer.update("Resting", 3000, 3000)
        timer.update("Working", 3200, 3200)
        self.assertTrue(timer.update("Working", 3260, 3260))

    def test_suspend_during_rest_resets_reminders(self):
        timer = tracker.ReminderTimer()
        timer.update("Working", 0, 0)
        self.assertTrue(timer.update("Working", 2400, 2400))
        timer.update("Resting", 2401, 2401)
        self.assertFalse(timer.update("Working", 2402, 6002))
        self.assertFalse(timer.update("Working", 4801, 8401))
        self.assertTrue(timer.update("Working", 4802, 8402))

    def test_suspend_during_work_does_not_count_as_work(self):
        timer = tracker.ReminderTimer()
        timer.update("Working", 0, 0)
        self.assertFalse(timer.update("Working", 1, 3601))
        self.assertFalse(timer.update("Working", 2399, 5999))
        self.assertTrue(timer.update("Working", 2400, 6000))

    def test_return_from_rest_logs_duration(self):
        with patch.object(tracker, "signal"), patch.object(tracker, "show_work_done"), \
             patch.object(tracker, "read_state", side_effect=["Resting", "Working"]), \
             patch.object(tracker.time, "monotonic", side_effect=[0, 1]), \
             patch.object(tracker.time, "clock_gettime", side_effect=[0, 300]), \
             patch.object(tracker.time, "sleep", side_effect=[None, KeyboardInterrupt]), \
             self.assertLogs(tracker.logger, level="INFO") as logs:
            with self.assertRaises(KeyboardInterrupt):
                tracker.main()
        self.assertIn("You rested 5m", logs.output[0])

    def test_screen_state_and_query_failure(self):
        for output, expected in [("The screensaver is inactive\n", "Working"),
                                 ("The screensaver is active\n", "Resting")]:
            with self.subTest(output=output), patch.object(
                tracker, "run_cmd", return_value=SimpleNamespace(returncode=0, stdout=output)
            ):
                self.assertEqual(tracker.read_state(), expected)
        with patch.object(tracker, "run_cmd", return_value=SimpleNamespace(
            returncode=1, stdout="The screensaver is inactive"
        )), self.assertLogs(tracker.logger, level="ERROR"):
            self.assertEqual(tracker.read_state(), "Unknown")

    def test_table_does_not_mutate_saved_timestamps(self):
        sessions = [{"start": "2020-01-01 10:00:00", "stop": "2020-01-01 10:40:00"}]
        with redirect_stdout(io.StringIO()):
            tracker.show_work_done_table(sessions)
            tracker.show_work_done_table(sessions)
        self.assertEqual(sessions[0]["start"], "2020-01-01 10:00:00")

    def test_show_work_done_only_displays_today(self):
        today = datetime.now().date()
        today_sessions = [{"start": "today"}]
        sessions = {today.isoformat(): today_sessions,
                    (today - timedelta(days=1)).isoformat(): [{"start": "yesterday"}]}
        with patch.object(tracker, "show_work_done_table") as show_table:
            tracker.show_work_done(sessions)
            show_table.assert_called_once_with(today_sessions)
            show_table.reset_mock()
            tracker.show_work_done({(today - timedelta(days=1)).isoformat(): []})
            show_table.assert_called_once_with([])

    def test_background_reminder_requests_notification_sound(self):
        with patch.object(tracker.sys, "stdout") as stdout, patch.object(
            tracker.subprocess, "run", return_value=SimpleNamespace(returncode=0)
        ) as run:
            stdout.isatty.return_value = False
            self.assertTrue(tracker.beep(45 * 60))
            command = run.call_args.args[0]
            self.assertEqual(command[0], "notify-send")
            self.assertIn("--app-name=Time for a break", command)
            self.assertIn("--hint=string:sound-name:message-new-instant", command)
            self.assertEqual(command[-2], "Time for a break")
            self.assertEqual(command[-1], "You've worked 45 minutes since your last proper break. "
                             "Take at least 5 minutes to rest.")
            stdout.write.assert_not_called()

    def test_notification_failure_is_logged(self):
        with patch.object(tracker.sys, "stdout") as stdout, patch.object(
            tracker.subprocess, "run", side_effect=FileNotFoundError("notify-send")
        ), self.assertLogs(tracker.logger, level="ERROR"):
            stdout.isatty.return_value = False
            self.assertFalse(tracker.beep(40 * 60))


if __name__ == "__main__":
    unittest.main()
