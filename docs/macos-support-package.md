# Optional macOS support package

`scripts/Get-Optimus-macOS-Support.command` installs a package from
[Ag3nt47/Optimus-macOS-Support](https://github.com/Ag3nt47/Optimus-macOS-Support).

## Automatic install and checks

When Optimus starts on a Mac it installs the pinned package (or updates it when
this Optimus pins a newer one) and runs `optimus-autorun.sh` in the background:
the read-only security, health, storage, startup, space, cleanup-scan,
leftover and large-file checks. Before running anything it re-checks every
installed file against the verified manifest; a changed file is never run.

The bottom-right corner of the Optimus window then shows **macOS support
package 1.3.0 installed** with the result (for example *Mac checks: 2
warnings · 3.4 GB can be cleaned*). Its menu can:

- open the latest reports (`~/Library/Application Support/Optimus/macos-support/reports/latest`)
- run the Mac checks again
- run **Mac deep clean** after showing exactly what it will remove
- turn automatic checks at startup off or on
- run the checks weekly while Optimus is closed (a per-user LaunchAgent)

Opening the command yourself in Finder still asks before downloading.

## What it adds

Mac versions of the Windows-only Optimus scripts:

| macOS script | Windows script |
| --- | --- |
| `safe-stop-optimus.sh` | `Safe-Stop-Optimus.ps1` |
| `read-optimus-performance.sh` | `Read-OptimusPerformance.ps1` |
| `continue-optimus-updates.sh` | `Continue-OptimusUpdates.ps1` / `.bat` |
| `check-optimus-drive-space.sh` | `Check-OptimusDriveBuffers.ps1` |

and Mac reviews for features that are Windows-only in the app: built-in
protection (XProtect, Gatekeeper, SIP, FileVault, firewall) in place of the
Defender scan, launchd startup items in place of startup entries and services,
TRIM/SMART/APFS health in place of drive optimization, and DNS/network reset
guidance. `optimus-compat.sh` reports which download and tools fit a given
Mac, including older macOS versions.

Version 1.3.0 adds `optimus-malware-scan.sh`, the Mac virus, malware and
spyware scan. Optimus runs it during cleanup only when *Scan for viruses,
malware and spyware* is turned on (it is off by default). It checks XProtect,
Gatekeeper and System Integrity Protection, launch agents and daemons that
start programs from temporary, shared, Downloads, cache or hidden folders or
unsigned programs, and Gatekeeper's assessment of every app; with ClamAV
installed (`brew install clamav`) it also scans Downloads, Desktop, shared and
temporary folders. It reports only and deletes nothing. The automatic checks
after launch run its quick part without ClamAV.

Versions 1.1.0 and 1.2.0 add Mac tools that go past the Windows feature set:

| Script | What it does | Changes files? |
| --- | --- | --- |
| `optimus-mac-cleanup.sh` | Deep clean: app caches and logs; browsers; Slack, Discord, Teams, Notion, Obsidian, Postman, Claude, VS Code, Cursor, Spotify, Steam; Adobe media caches; Xcode (DerivedData, caches, docs, device support), simulators, Swift PM, Carthage, CocoaPods, JetBrains, Android; npm, Yarn, pnpm, Bun, Deno, Gradle, Cargo, Go, pip, uv, Poetry, Composer; Homebrew, Conda; `.ipsw`/`.ipa`. Opt-in: old macOS installers and old Downloads disk images to the Bin, font cache, privacy lists. Reports damaged preference files | Only with `--clean` |
| `optimus-large-files.sh` | Largest folders and files, old installers in Downloads, iOS backups, local snapshots | No |
| `optimus-app-leftovers.sh` | Support files of apps no longer installed | Only `--trash ID` (moves to the Bin) |
| `optimus-system-health.sh` | Memory pressure, swap, CPU hogs, heat, battery, Time Machine, Spotlight | No |
| `optimus-duplicates.sh` | Identical files by SHA-256 | No |
| `optimus-autorun.sh` | Runs the checks, keeps ten reports, writes `summary.json` | No (unless `--clean`) |

## How it is verified

The command pins one commit of the support repository and the SHA-256 and size
of its `pack-manifest.txt`. Every listed file must match its own SHA-256 and
size, paths are restricted to `scripts/`, `docs/`, `README.md` and `LICENSE`,
downloads are HTTPS-only with redirects refused, and nothing is installed until
every file has verified. It uses only `/bin/sh`, `curl` and `shasum`, so it
works with the prebuilt app and on older macOS, and never asks for
administrator rights.

Files are installed in
`~/Library/Application Support/Optimus/macos-support/current/`, with the
verified manifest beside them as `manifest.txt`. `--uninstall` also removes the
reports and the weekly schedule.

```sh
sh scripts/Get-Optimus-macOS-Support.command --status
sh scripts/Get-Optimus-macOS-Support.command --uninstall
```

In the prebuilt Mac app the command is inside the bundle at
`Optimus.app/Contents/Resources/source/scripts/`.
