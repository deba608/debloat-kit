"""Drive Obtainium on a disposable GitHub Actions emulator."""

import os
import re
import subprocess
import time
import xml.etree.ElementTree as ET


def shell(*args):
    return subprocess.check_output(["adb", "shell", *args], text=True).strip()


def main():
    if os.getenv("GITHUB_ACTIONS") != "true" or shell("getprop", "ro.kernel.qemu") != "1":
        raise SystemExit("This test is for the CI emulator only")
    pkg = "io.github.deba608.debloatkit"
    manager = "dev.imranr.obtainium"
    link = "obtainium://add/https://github.com/deba608/debloat-kit"
    shell("am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", link, manager)
    last = None
    unchanged = 0
    for _ in range(38):
        time.sleep(2)
        if f"installer={manager}" in shell("pm", "list", "packages", "-i", pkg):
            print("Installer verified:", manager)
            return
        if "dumped" not in shell("uiautomator", "dump", "/sdcard/ui.xml").lower():
            continue
        tree = ET.fromstring(shell("cat", "/sdcard/ui.xml"))
        labels = {}
        for node in tree.iter("node"):
            if node.get("package") not in (manager, "com.google.android.packageinstaller",
                                          "com.android.packageinstaller", "com.android.permissioncontroller"):
                continue
            label = node.get("text") or node.get("content-desc")
            if label and node.get("enabled") == "true":
                labels[label] = node.get("bounds")
        if labels != last:
            print(list(labels)[:22], flush=True)
            last = labels
            unchanged = 0
        unchanged += 1
        if unchanged == 5 and "Add app" in labels and "Add" not in labels:
            shell("am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", link, manager)
        if unchanged > 12:
            break
        for text in ("Okay", "Update", "Install", "Add", "Continue", "OK", "Allow", "Confirm"):
            bounds = next((rect for label, rect in labels.items() if label.lower() == text.lower()), None)
            if bounds:
                x, y, right, bottom = map(int, re.findall(r"\d+", bounds))
                shell("input", "tap", str((x + right) // 2), str((y + bottom) // 2))
                break
    raise SystemExit("Obtainium did not finish the upgrade")


if __name__ == "__main__":
    main()
