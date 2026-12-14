"""Install or remove the current user's public-data capture job on macOS."""

import argparse
import os
import plistlib
import subprocess
import sys
from pathlib import Path

from src.core import OUT, ROOT, require

LABEL = "local.fpl-pro.capture"
PLIST = Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
DOMAIN = f"gui/{os.getuid()}"


def configure(remove=False):
    args = [sys.executable, "-m", "src.ingest.run", "due"]
    if PLIST.exists():
        old = plistlib.loads(PLIST.read_bytes())
        require(
            old.get("WorkingDirectory") == str(ROOT),
            "A different checkout owns this job",
        )
        subprocess.run(["launchctl", "bootout", DOMAIN + "/" + LABEL], check=False)
        PLIST.unlink()
    if remove:
        return
    OUT.mkdir(exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    job = dict(
        Label=LABEL,
        ProgramArguments=args,
        WorkingDirectory=str(ROOT),
        StartInterval=600,
        RunAtLoad=True,
        StandardOutPath=str(OUT / "capture.log"),
        StandardErrorPath=str(OUT / "capture.err"),
    )
    PLIST.write_bytes(plistlib.dumps(job))
    subprocess.run(["launchctl", "bootstrap", DOMAIN, str(PLIST)], check=True)
    print(PLIST)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--remove", action="store_true")
    configure(parser.parse_args().remove)
