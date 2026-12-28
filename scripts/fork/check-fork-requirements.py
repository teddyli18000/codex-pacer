#!/usr/bin/env python3
"""Formal compliance verifier for teddyli18000/codex-pacer fork requirements.

Checks:
1. Automatic updates are disabled on both macOS and Windows, and no feed/download
   URL points back to RyanZhangNTU/codex-pacer.
2. The independent DisplayZone (display time zone) selector is present and wired
   across macOS Swift, Windows C#, Windows Swift engine, and localization catalogs.
3. Fork documentation (FORK_REQUIREMENTS.md, AGENTS.md) and manual release workflow
   (.github/workflows/fork-release.yml) conform to manual-only unsigned/ad-hoc policy.
4. Upstream platform & localization contract checks pass.
"""

from __future__ import annotations

import json
import pathlib
import plistlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
FORK_REPO = "teddyli18000/codex-pacer"
UPSTREAM_REPO = "RyanZhangNTU/codex-pacer"


class ComplianceError(Exception):
    pass


def read(rel: str) -> str:
    path = ROOT / rel
    if not path.is_file():
        raise ComplianceError(f"Missing required file: {rel}")
    return path.read_text(encoding="utf-8")


def require_contains(rel: str, needle: str, label: str) -> None:
    text = read(rel)
    if needle not in text:
        raise ComplianceError(f"[{label}] Expected snippet not found in {rel}: {needle!r}")


def require_not_contains(rel: str, needle: str, label: str) -> None:
    text = read(rel)
    if needle in text:
        raise ComplianceError(f"[{label}] Forbidden snippet found in {rel}: {needle!r}")


def check_no_auto_updates() -> None:
    label = "no-auto-updates"
    plist_path = ROOT / "native/Info.plist"
    with plist_path.open("rb") as fh:
        plist = plistlib.load(fh)

    if plist.get("SUEnableAutomaticChecks") is not False:
        raise ComplianceError(f"[{label}] native/Info.plist SUEnableAutomaticChecks must be false")
    if plist.get("SUAutomaticallyUpdate") is not False:
        raise ComplianceError(f"[{label}] native/Info.plist SUAutomaticallyUpdate must be false")
    if plist.get("SUAllowsAutomaticUpdates") is not False:
        raise ComplianceError(f"[{label}] native/Info.plist SUAllowsAutomaticUpdates must be false")

    feed_url = str(plist.get("SUFeedURL", ""))
    if FORK_REPO not in feed_url or UPSTREAM_REPO in feed_url:
        raise ComplianceError(f"[{label}] native/Info.plist SUFeedURL must point to {FORK_REPO}, got {feed_url!r}")

    require_contains("native/Sources/PacerIsland/PacerMain.swift", "AppUpdater(enabled: false)", label)
    require_not_contains("native/Sources/PacerIsland/PacerMain.swift", "AppUpdater(enabled: !model.isDemo)", label)

    require_contains("windows/Desktop/AppWindowsUpdates.cs", "else channel = null;", label)
    require_not_contains("windows/Desktop/AppWindowsUpdates.cs", "else channel = demo ? null : WindowsUpdateChannel.Production;", label)

    require_contains("windows/UpdateSupport/UpdateCatalog.cs", f"https://github.com/{FORK_REPO}/releases/latest/download/appcast-windows.xml", label)
    require_not_contains("windows/UpdateSupport/UpdateCatalog.cs", UPSTREAM_REPO, label)

    require_contains("windows/Desktop/SettingsPagePolicy.cs", f"https://github.com/{FORK_REPO}/releases/latest", label)
    require_not_contains("windows/Desktop/SettingsPagePolicy.cs", UPSTREAM_REPO, label)
    print("PASS [1/4] Auto-updates disabled & feed URLs isolated to fork")


def check_display_time_zone() -> None:
    label = "display-time-zone"
    require_contains("native/Sources/PacerCore/Localization.swift", "public enum DisplayZone", label)
    require_contains("native/Sources/PacerCore/Localization.swift", 'public static let defaultsKey = "displayTimeZone"', label)
    require_contains("native/Sources/PacerCore/Localization.swift", "public static var timeZone: TimeZone { DisplayZone.current }", label)
    require_contains("native/Sources/PacerCore/QuotaCycleChartPresentation.swift", "calendar: Calendar? = nil", label)
    require_contains("native/Sources/PacerCore/QuotaHistoryPresentation.swift", "DisplayZone.current.identifier", label)
    require_contains("native/Sources/PacerIsland/QuotaCycleChart.swift", "DisplayZone.current.identifier", label)
    require_contains("native/Sources/PacerIsland/SettingsView.swift", 'settings.display_time_zone', label)
    require_contains("native/Sources/PacerIsland/SettingsView.swift", "DisplayZone.defaultsKey", label)
    require_contains("native/Tests/PacerCoreTests/LocalizationTests.swift", "testDisplayZoneDefaultsToSystemAndResolvesIdentifiers", label)

    require_contains("windows/Desktop/DesktopPreferences.cs", 'public string DisplayTimeZone { get; init; } = "system";', label)
    require_contains("windows/Desktop/DesktopPreferences.cs", "displayTimeZone = DisplayTimeZone", label)
    require_contains("windows/Desktop/SettingsWindow.cs", "settings.display_time_zone", label)
    require_contains("windows/EngineSupport/EngineProtocol.swift", "var displayTimeZone: String?", label)
    require_contains("windows/EngineSupport/PacerEngine.swift", "DisplayZone.defaultsKey", label)

    eqh = read("windows/EngineSupport/EngineQuotaHistory.swift")
    if "L10n.timeZone.identifier" in eqh or eqh.count("DisplayZone.current.identifier") < 2:
        raise ComplianceError(f"[{label}] EngineQuotaHistory.swift must use DisplayZone.current.identifier in all chart contexts")

    for loc_file in [
        "native/Sources/PacerCore/Resources/en.lproj/Localizable.strings",
        "native/Sources/PacerCore/Resources/zh-Hans.lproj/Localizable.strings",
    ]:
        require_contains(loc_file, '"settings.display_time_zone"', label)

    for json_file in [
        "windows/Desktop/Assets/Localization/en.json",
        "windows/Desktop/Assets/Localization/zh-Hans.json",
        "windows/EngineSupport/Resources/Localization/Catalogs/en.json",
        "windows/EngineSupport/Resources/Localization/Catalogs/zh-Hans.json",
    ]:
        data = json.loads(read(json_file))
        strings = data.get("strings", data)
        if "settings.display_time_zone" not in strings:
            raise ComplianceError(f"[{label}] Missing settings.display_time_zone in {json_file}")

    print("PASS [2/4] Display time zone (DisplayZone) wired across macOS, Windows, and localization")


def check_docs_and_workflows() -> None:
    label = "docs-and-workflows"
    require_contains("FORK_REQUIREMENTS.md", "Never update automatically", label)
    require_contains("FORK_REQUIREMENTS.md", "Keep the display time zone selector", label)
    require_contains("AGENTS.md", "FORK_REQUIREMENTS.md", label)
    require_contains("docs/guide.md", "display time zone", label)
    require_contains("docs/guide.zh-CN.md", "显示时区", label)

    wf = read(".github/workflows/fork-release.yml")
    if "appcast" in wf.lower():
        raise ComplianceError(f"[{label}] fork-release.yml must not generate or ship Sparkle appcast feeds")
    require_contains(".github/workflows/fork-release.yml", "check-fork-requirements.py", label)
    require_contains(".github/workflows/fork-compliance.yml", "check-fork-requirements.py", label)
    print("PASS [3/4] Fork docs and release/compliance workflows verified")


def check_contracts() -> None:
    cmds = [
        [sys.executable, "scripts/windows/test_contract.py"],
        [sys.executable, "scripts/windows/check-contract.py"],
        [sys.executable, "scripts/windows/build-localization.py", "--check"],
    ]
    for cmd in cmds:
        proc = subprocess.run(cmd, cwd=ROOT, text=True)
        if proc.returncode != 0:
            raise ComplianceError(f"[contracts] Command failed ({proc.returncode}): {' '.join(cmd)}")
    print("PASS [4/4] Platform and localization contracts passed")


def main() -> int:
    try:
        check_no_auto_updates()
        check_display_time_zone()
        check_docs_and_workflows()
        check_contracts()
    except ComplianceError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print("ALL FORK COMPLIANCE CHECKS PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
