#!/usr/bin/python3

from datetime import datetime
import argparse
import json
import logging
import math
import os
from rich.console import Console
from rich.table import Table
from signal import signal, SIGINT, SIGTERM
import subprocess
import sys
import time


SHORT_DATE_FORMAT = "%Y-%m-%d"
LONG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
SUPER_LONG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def run_cmd(cmd, *f_args, **kwargs):
    '''Run a command with the shell and stderr,stdout redirected'''
    return subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding='utf-8', *f_args, **kwargs)


def text_to_state(txt):
    txt = txt.strip().lower()
    if txt in ("inactive", "not running!"):
        return "Working"
    elif txt == "active":
        return "Resting"
    logger.error(f"txt:{txt}")
    return "Unknown"


def read_state():
    out = run_cmd("gnome-screensaver-command --query")
    if out.returncode != 0:
        logger.error("Could not query the screensaver: %s", out.stdout.strip())
        return "Unknown"
    return text_to_state(out.stdout.strip().split("creensaver is ")[-1])


class ReminderTimer:
    def __init__(self):
        self.state = "Unknown"
        self.last_work_time = None
        self.last_rest_time = None
        self.work_seconds = 0
        self.rest_seconds = 0
        self.next_reminder = 40 * 60

    def update(self, state, work_time, rest_time):
        # Work excludes suspend, but an observed locked rest includes it.
        work_elapsed = 0 if self.last_work_time is None else work_time - self.last_work_time
        rest_elapsed = 0 if self.last_rest_time is None else rest_time - self.last_rest_time
        if self.state == "Working":
            self.work_seconds += work_elapsed
        elif self.state == "Resting":
            self.rest_seconds += rest_elapsed
            if self.rest_seconds >= 5 * 60:
                self.work_seconds = 0
                self.next_reminder = 40 * 60
        if state != "Resting":
            self.rest_seconds = 0
        self.state = state
        self.last_work_time = work_time
        self.last_rest_time = rest_time

        if state == "Working" and self.work_seconds >= self.next_reminder:
            self.next_reminder = self.work_seconds + 60
            return True
        return False


def store_work_done(work_done):
    with open("work_done.json", "w") as json_file:
        json.dump(work_done, json_file, default=str)


def load_work_done():
    if not os.path.isfile("work_done.json"):
        return {}

    with open("work_done.json") as json_file:
        return json.load(json_file)


def beep(work_seconds):
    # Notifications work without a terminal; the sound is controlled by GNOME.
    success = False
    try:
        result = subprocess.run(
            ["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications",
             "--object-path", "/org/freedesktop/Notifications",
             "--method", "org.freedesktop.Notifications.Notify", "--",
             "Time for a break", "0", "", "Time for a break",
             f"You've worked {int(work_seconds // 60)} minutes since your last proper break. "
             "Take at least 5 minutes to rest.", "[]",
             "{'transient': <true>, 'sound-name': <'message-new-instant'>}", "-1"],
            capture_output=True, text=True, check=False,
        )
        if result.returncode:
            logger.error("Could not send reminder: %s", result.stderr.strip())
        else:
            success = True
    except OSError as exc:
        logger.error("Could not send reminder: %s", exc)
    if sys.stdout.isatty():
        sys.stdout.write('\a')
        sys.stdout.flush()
    return success


def get_formatted_duration(seconds):
    seconds = math.floor(seconds)
    minutes = math.floor(seconds / 60)
    hours = math.floor(minutes / 60)

    if minutes == 0:
        return f"{seconds}s"

    if hours == 0:
        return f"{minutes}m"

    minutes = minutes - hours * 60
    return f"{hours}h{minutes}m"


def show_work_done_table(work_done):
    if len(work_done) == 0:
        return

    total_seconds = 0
    console = Console()
    table = Table(show_header=True, header_style="bold magenta")
    all_columns = list(work_done[0].keys())
    columns = []
    for column in all_columns:
        if any([column in result for result in work_done]):
            columns.append(column)
            table.add_column(column)
    table.add_column("duration", justify="right")
    for row in work_done:
        strings = []
        for column in columns:
            if column in row:
                strings.append(str(row[column]))
            else:
                strings.append("")
        # Display saved timestamps without changing the records in memory.
        start_time = datetime.fromisoformat(row["start"]) if isinstance(row["start"], str) else row["start"]
        stop_time = datetime.fromisoformat(row["stop"]) if isinstance(row["stop"], str) else row["stop"]
        duration = (stop_time - start_time).total_seconds()
        total_seconds += duration
        strings.append(get_formatted_duration(duration))
        table.add_row(*strings)
    strings = [""] * max(0, len(columns) - 1) + ["Total:", get_formatted_duration(total_seconds)]
    table.add_row(*strings)
    console.print(table)


def show_work_done(work_done):
    # Keep historical records, but display only the current day's sessions.
    today = datetime.now().strftime(SHORT_DATE_FORMAT)
    show_work_done_table(work_done.get(today, []))


def add_work_done(start, stop):
    now_str = datetime.now().strftime(SHORT_DATE_FORMAT)

    if now_str not in work_done.keys():
        work_done[now_str] = []
    work_done[now_str].append({"start": start.strftime(SUPER_LONG_DATE_FORMAT),\
                               "stop": stop.strftime(SUPER_LONG_DATE_FORMAT)})


def sigint_handler(signal_received, frame):
    logger.info('Stopping and saving the current work session')

    if start is not None:
        add_work_done(start, datetime.now())
        store_work_done(work_done)

    show_work_done(work_done)
    exit(0)


work_done = load_work_done()
start = None

logger = logging.getLogger("logger")
level = logging.DEBUG
logger.setLevel(logging.DEBUG)
c_handler = logging.StreamHandler()
c_handler.setLevel(level)
c_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-8s %(message)s", LONG_DATE_FORMAT))
logger.addHandler(c_handler)

def main():
    global start
    signal(SIGINT, sigint_handler)
    signal(SIGTERM, sigint_handler)

    show_work_done(work_done)

    timer = ReminderTimer()
    prev_state = "Unknown"
    while True:
        state = read_state()
        rest_time = time.clock_gettime(time.CLOCK_BOOTTIME)
        if prev_state == "Resting" and state == "Working":
            rested = timer.rest_seconds + rest_time - timer.last_rest_time
            if rested > 1:
                logger.info("You rested %s", get_formatted_duration(rested))
        reminder_due = timer.update(state, time.monotonic(), rest_time)
        if state != prev_state and prev_state == "Working":
            add_work_done(start, datetime.now())
            show_work_done(work_done)
            store_work_done(work_done)
            start = None
        if state != prev_state and state == "Working":
            start = datetime.now()
        prev_state = state
        if reminder_due:
            beep(timer.work_seconds)
        time.sleep(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Remind yourself to take movement breaks.")
    parser.add_argument("--test-notification", action="store_true",
                        help="send one test reminder and exit")
    args = parser.parse_args()
    if args.test_notification:
        sys.exit(0 if beep(40 * 60) else 1)
    main()
