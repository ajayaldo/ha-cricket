"""Run the dashboard card's own tests, in card.html, in headless Chrome."""

import os
import re
import shutil
import subprocess
from pathlib import Path
from threading import Timer

import pytest

PAGE = Path(__file__).with_name("card.html")
RESULT = re.compile(r'"card-test (.*)", source: ')
BROWSERS = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "chrome",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
)


def test_card_and_page(tmp_path):
    browser = next(filter(None, map(shutil.which, BROWSERS)), None)
    if not browser:
        if os.environ.get("CI"):
            pytest.fail("Chrome is missing, so the card can't be tested")
        pytest.skip("needs Chrome or Chromium")
    command = [
        browser,
        "--headless",
        "--disable-gpu",
        "--no-first-run",
        "--enable-logging=stderr",  # The page reports through its console
        f"--user-data-dir={tmp_path}",
        "--host-resolver-rules=MAP * ~NOTFOUND",  # Stay off the network
        PAGE.as_uri(),
    ]
    log, results = [], []
    with subprocess.Popen(
        command,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    ) as chrome:
        # Reading waits for the next line, so stop Chrome if it hangs.
        timer = Timer(60, chrome.kill)
        timer.start()
        try:
            for line in chrome.stderr:
                log.append(line)
                if found := RESULT.search(line):
                    results.append(found[1])
                    if found[1].startswith("done "):
                        break
        finally:
            timer.cancel()
            chrome.terminate()
    assert results and results[-1].startswith("done "), "".join(log[-20:])
    failed = [line for line in results[:-1] if not line.startswith("ok ")]
    assert not failed, "\n".join(failed)
    assert len(results) > 1
