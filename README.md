# Optimus: Computer optimization tool

**Cleanup, privacy, updates and troubleshooting in one free, open-source desktop app.** Optimus puts local maintenance under your control on Windows, macOS and Linux: choose the scope, run your saved choices with one click, and inspect the results, without a subscription.

[See the demos](#see-optimus-in-action) · [Capabilities](#what-optimus-can-do) · [Get started](#download-and-run) · [User guide](docs/USER_GUIDE.md) · [Full feature matrix](docs/FEATURES.md)

| Your computer | One-click download |
| --- | --- |
| Windows 10/11, Intel/AMD 64-bit | [Download for Windows](https://github.com/Ag3nt47/Optimus/releases/latest/download/Optimus-Windows-x64.zip)<br><sub>65.64 MiB compressed</sub> |
| macOS, Apple Silicon (M-series) | [Download for Mac — Apple Silicon](https://github.com/Ag3nt47/Optimus/releases/latest/download/Optimus-macOS-arm64.zip)<br><sub>48.44 MiB compressed</sub> |
| macOS, Intel | [Download for Mac — Intel](https://github.com/Ag3nt47/Optimus/releases/latest/download/Optimus-macOS-x64.zip)<br><sub>52.93 MiB compressed</sub> |
| Linux, Intel/AMD 64-bit | [Download for Linux](https://github.com/Ag3nt47/Optimus/releases/latest/download/Optimus-Linux-x86_64.tar.gz)<br><sub>92.87 MiB compressed</sub> |
| Editable source, every platform | [Download source](https://github.com/Ag3nt47/Optimus/releases/latest/download/Optimus-Source.zip)<br><sub>5.58 MiB compressed</sub> |

Download sizes shown are for **v0.12.44**.

[Release notes and SHA256 checksums](https://github.com/Ag3nt47/Optimus/releases/latest) · [Platform capabilities and installation](docs/PLATFORMS.md)

## See Optimus in action

![Optimus sample-data demo: main menu, four worker cards, completion results and Sandbox](docs/media/optimus-demo.gif)

These demos show the actual Qt interface with sample data. No host maintenance runs during capture.

[![Watch the Optimus sample-data walkthrough; four worker cards with separate progress and status](docs/media/optimus-workers.png)](docs/media/optimus-walkthrough.mp4)

[Watch/download the MP4 walkthrough](docs/media/optimus-walkthrough.mp4) · [Full screenshot gallery and capture details](docs/DEMOS.md)

![Illustrative battery and physical-drive readings with local per-device history](docs/media/optimus-hardware-health.png)

Select or copy the current readings, and refresh them while maintenance continues. Local per-device graphs retain the first baseline and leave unavailable measurements as gaps. [Health and history details](docs/hardware-health.md)

## What Optimus can do

- **Cleanup:** Preview selected temporary files, diagnostics and rebuildable app caches with age limits and local logs.
- **Browsers:** Clean supported cache, history, cookies and download lists; preserve passwords, bookmarks and chosen cookie domains.
- **Windows privacy/debloat:** Separate switches remove Microsoft 365 desktop suites, perpetual Office, Hub/companions, new Outlook, Edge and selected consumer apps. Windows App remote access stays protected. [Removal and privacy choices](docs/office-edge-removal.md)
- **Updates:** Manage supported app offers, package rules and Windows Update drivers with scoped approval and backup checks. macOS supports Apple Software Update, Homebrew and an optional pinned Mac App Store provider. Opt in to verified portable updates for an explicitly registered Windows ArtCraft suite. [Craft update scope](docs/CraftUpdates.md)
- **Security:** Run Defender quick scans and review threats, supported corrections and eligible Windows Security/Critical updates.
- **Automatic efficiency:** Avoid repeated inventory queries and redundant eligible Defender scans, with lighter live monitoring and adjustable settings. [How it works](docs/automatic-efficiency.md)
- **Automatic follow-through.** Apply supported fixes, verify late app-version registration and advance the update queue after confirmed package download failures. Recommendations distinguish installed fixes from Windows controls and coverage reports. [What runs automatically](docs/automatic-remediation.md)
- **Processes/startup:** Inspect CPU/RAM/I/O and ownership; control eligible priorities, affinity, pause/resume, startup entries and Windows services.
- **Storage:** Find large files, track folder growth, verify SHA256 duplicates and optimize eligible Windows SSDs/HDDs.
- **Hardware health:** Automatically check battery capacity, drive condition and available temperature, error and SSD endurance readings. Select/copy the report, refresh it while maintenance runs, and compare local per-device baseline graphs. [Readings, sources and limits](docs/hardware-health.md)
- **macOS support package:** Installed and verified automatically on a Mac; read-only Mac checks run after each launch and the window's bottom-right notice shows the result. Adds Mac deep clean (app, browser, chat-app and developer caches, Xcode, Homebrew), app-leftover, space and duplicate finders, and a memory/battery/heat/Time Machine health check. [macOS support package](docs/macos-support-package.md)
- **Cloud:** Review personal OneDrive duplicates on Windows with your own connected account and approved folders.
- **Automation:** Schedule maintenance while open; add Smart Cleaning, browser-exit, low-space, workload and retention options.
- **Recovery:** Inspect verified outcomes, supported undo, browser backups, driver rollback and Windows restore-point tools.
- **Advanced tools:** Use local diagnostics, encryption, split/join, selective registry repair, compatibility tools and command-line reports.
- **Sandbox/platforms:** Edit source with history/restart, choose themes, check self-updates and use native Windows/macOS/Linux builds.

<details>
<summary>Detailed capabilities, provider coverage and platform limits</summary>

- **Clean clutter and browser data.** Preview selected temporary files, error reports, crash dumps and graphics caches. Clean supported Chromium/Firefox cache, history, cookies and download-list records, with cookie exceptions and close-or-skip choices. Optional Discord, Spotify, Steam and Teams web-cache recipes have separate limits. Passwords, bookmarks and downloaded files are excluded. [Cleanup and privacy choices](docs/REMOVAL_OPTIONS.md)
- **Choose Windows privacy and debloat actions.** Review supported advertising, optional diagnostics, cloud speech, voice activation, activity history and Recall controls. Select curated consumer apps, Microsoft 365 desktop suites, perpetual Office, Hub/companions, new Outlook and Edge separately. Windows App remote access and shared runtimes remain protected; approved reappearance checks can remove returning selected apps. Build, edition and management limits apply. [Office, Edge and privacy scope](docs/office-edge-removal.md) · [Other cleanup options](docs/REMOVAL_OPTIONS.md)
- **Maintain supported apps and drivers.** Review or approve exact/all-supported WinGet app offers, per-app update rules and Windows-only Keep installed/Keep uninstalled rules. Windows Update driver offers need matching approval, backup and quiet-install checks. macOS inventories standard/Spotlight application bundles and installed extensions; Homebrew, exact Apple Software Update offers and exact App Store IDs through the optional pinned provider can use the saved native update scope. Apt and dnf cover supported Linux packages; pacman stays review-only. Existing Chocolatey is optional with separate ownership limits. [App policies](docs/APP_POLICIES.md) · [Additional updater](docs/additional-package-updates.md)
- **Review security with native tools.** Run Windows Defender quick scans for viruses, malware and spyware; review current threats before requesting removal. Supported Defender/firewall corrections and Windows Security/Critical updates retain their own approvals. OEM/vendor-only and legacy/community patch routes provide source information for review. [Scan and threat review](docs/antimalware-scan.md) · [Automatic/manual boundaries](docs/ONE_CLICK_COVERAGE.md)
- **Understand background work.** Inspect measured process CPU/RAM/I/O, ownership and startup evidence; choose eligible priority, affinity, pause/resume and startup actions. Windows adds protected third-party service controls, read-only task inventory, Task Scheduler access and read-only audit schedules. The tray context menu opens or quits Optimus; Explorer shell-extension management is unavailable. [Process and system tools](docs/USER_GUIDE.md)
- **Explore storage and duplicates.** Find large files and folder growth, compare local duplicates with SHA256, and recycle selected extras after verifying a retained copy. Eligible Windows internal drives can use native SSD TRIM/HDD optimization. Windows personal OneDrive review/recycling needs your own app registration, account connection and scoped approval. [Storage/retention](docs/cleanup-storage-toolkit.md) · [Platform matrix](docs/PLATFORMS.md)
- **Automate approved choices.** Use launch, daily, weekly or calendar-month cadence; optional Smart Cleaning, browser-exit cleanup and low-space cleanup run while Optimus is open. Add supported workload, idle, power, full-screen, network-cost and time-window conditions. Codex archive, inactive Angerona log and incomplete-download retention are separate opt-ins. [Maintenance toolkit](docs/maintenance-toolkit.md) · [Retention choices](docs/APP_POLICIES.md#optional-retention-cleanup-and-drive-space-warnings)
- **See outcomes and recovery.** Separate worker cards retain progress, failures, skips and unknown outcomes. Back/Next/Cancel controls stop at supported boundaries. Recorded changes offer supported undo, browser rollback copies, driver recovery or native restore routes. Eligible installer-payload cleanup tracks successful disposable downloads. [Worker controls](docs/worker-layout-and-skip.md) · [Recovery/file tools](docs/REMOVAL_OPTIONS.md#recovery-and-file-tools) · [Payload cleanup](docs/update-payload-cleanup.md)
- **Reach for advanced tools when needed.** Inspect resource history, available hardware/battery/boot/pagefile facts and installer headroom. Apply eligible native power preferences with recorded undo; request Windows DISM/SFC checks and separately approve repair. Use authenticated file encryption/decryption, checksummed split/join, separately reviewed file overwriting and narrow Windows current-user App Paths repair. CLI reports, update-only continuation, safe stopping and scoped compatibility tools are available. [Diagnostics](docs/performance-diagnostics.md) · [Power/compatibility](docs/SPEED_ENHANCEMENTS.md) · [Update continuation](docs/update-continuation.md)
- **Make the app yours.** Sandbox edits bundled source with validation, history, export, revert and a ready-checked restart. Choose themes and reduced motion. Stable GitHub release checks offer guarded automatic replacement on supported Windows installations and manual native downloads elsewhere. [Self-update scope](docs/SELF_UPDATE.md) · [Platforms and source](docs/PLATFORMS.md)

The [full feature matrix](docs/FEATURES.md) records implementation and recovery limits; the [comparison and roadmap](docs/COMPARISON-2026-10.md) separates current tools from remaining work. No update offer does not prove every app or driver is current. Privacy controls cannot stop all third-party tracking, and maintenance does not guarantee a speed gain. Third-party accounts, licences and services are not bundled.

| Shared native tools | Additional Windows integrations | Native platform limits |
| --- | --- | --- |
| Scoped cleanup, supported browser profiles, process analysis, disk/duplicate tools, file utilities, Sandbox and recorded recovery | Appx debloat, supported Windows privacy controls, WinGet presence rules, Windows Update drivers/security patches, Defender, driver backup/rollback, System Restore, selective registry review and personal OneDrive | macOS has no CPU-affinity control; Safari cleanup is unavailable. macOS/Linux do not implement automatic app-presence changes or Windows-specific tools. Cloud covers personal OneDrive on Windows only; business/shared drives, SharePoint, Google Drive and Dropbox are unsupported. See the [platform matrix](docs/PLATFORMS.md). |

</details>

The dark blue/orange presentation and reveal animations are adapted from MIT-licensed [AngeronaSuite](https://github.com/Ag3nt47/AngeronaSuite).

## Cleaning, performance and privacy first

- **Review before Auto Clean.** Normal launches show saved app removals, files and browser records. Choose **Auto Clean** or the default **Adjust settings**. The optional **Auto clean with these settings** choice approves unattended sign-in/launch cleanup for that exact saved scope instead.
- **Reduce everyday background overhead.** Inspect measured process CPU/RAM/I/O, tune approved startup entries, clean selected junk/browser categories and use supported power and SSD/HDD maintenance.
- **Opt in to ongoing cleaning.** Smart Cleaning uses a configurable threshold (500 MB initially), browser-exit cleanup uses saved privacy choices, and daily/weekly/monthly cadence runs while the app is open. Opera is off by default.
- **Choose retained-data cleanup individually.** Archived Codex conversations, inactive supported Windows Angerona logs and incomplete download fragments have separate default-off choices. Each starts at 7 days, adjustable independently from 1 to 3650 days. Archived conversations are personal history; deletion requires verified archived state through the supported official integration and has no automatic undo. Completed downloads and active/unknown fragments are preserved; old paused fragments can be discarded. Full mode and general Cleanup Select all do not opt you into these scopes.
- **Watch free disk space.** A read-only before/after check starts on and warns when supported drives fall below the selected 1–2 GiB target, initially 2 GiB. Results retain each drive's observed free space, target and shortfall. This check does not allocate an exclusive reserve or authorize extra deletion.
- **Keep decisions and outcomes visible.** Scoped app/driver updates, separate worker status cards, cooperative stopping and verified recovery tools retain failures and unknown outcomes.
- **Control individual worker items.** Back reviews previous results. Next requests a skip of the live item; Cancel affects that item. Active installers finish and save their actual outcome before another item starts. Retry skipped work through a fresh reviewed run.
- **Set persistent app choices.** In Updates, choose Follow global settings, Always update or Always ignore updates, alongside Keep current state, Keep installed or Keep uninstalled. Exact saved rules are opt-in; supported Windows WinGet presence rules reinstall missing apps or remove returning apps during maintenance.

Review the **[Office, Edge and Windows privacy choices](docs/office-edge-removal.md)** and **[all cleanup options](docs/REMOVAL_OPTIONS.md)** before saving debloat settings. Full desktop Microsoft 365, perpetual Office, Hub/companions, new Outlook and Edge have separate switches, alongside individual consumer-app checkboxes. New Windows setups select these removal groups by default and show them for review. Windows App remote access, Bing Wallpaper and shared runtimes remain protected. Reappearance checks can remove selected apps after Windows or an installer restores them; supported policy blocking has explicit edition/domain limits, and Windows Update stays enabled. Extra file tools and recovery live in Settings; irreversible overwriting is never part of Auto Clean.

**Windows App is always protected** (`MicrosoftCorporationII.Windows365_8wekyb3d8bbwe`), including its remote-access use. Its checked keep row cannot be cleared or changed by Select all. Optimus also leaves its updates, running processes and package data alone; its former dedicated uninstall action is unavailable. Use **Settings → Protected apps** to keep additional supported applications during Optimus debloat and per-app removal.

**Unattended mode is off by default.** Enable it in initial setup or Settings to launch at sign-in and clean/update without Optimus questions. Save whether open browsers are skipped (default) or requested to close gracefully. Windows administrator consent and operating-system/vendor requirements remain in effect; interactive/unsupported work is left in results. Manual recommendations remain visible without opening questions. Changed scopes invalidate the saved approval until reviewed and saved again. No automatic reboot or forced browser termination is requested.

## Download and run

Choose your native download above; Python is included. **Windows:** extract the entire ZIP and open `Optimus/Optimus.exe`, keeping `_internal` and `source` beside it. **macOS:** extract the ZIP, move `Optimus.app` to `/Applications` or `~/Applications`, and open it. **Linux:** extract the tar archive and run `./Optimus/Optimus`; keep supporting files together. Linux needs a graphical desktop, glibc 2.35 or newer and the listed Qt runtime libraries.

The Windows executable is currently unsigned. macOS builds are ad-hoc signed, without Developer ID signing or notarization; review a blocked first open through the normal Privacy & Security interface. Do not disable operating-system protections. Windows can request normal administrator consent; declining defers protected actions. Do not run the entire macOS/Linux GUI as root; package-manager authorization remains separate. [Installation requirements](docs/PLATFORMS.md#installation)

Review and save the first-start choices, then choose **Auto Clean** at the launch review to run that saved scope. **Adjust settings** is the default. **Save choices** and **Run selected maintenance now** are separate actions; closing the review leaves automation paused.

### Current release

The published downloads above identify the available release and file sizes. The updated removal settings distinguish full Microsoft 365 desktop suites and perpetual Office from their Store apps, keep Windows App remote access protected, and offer approved reappearance checks. See the [switch-by-switch guide and setup example](docs/office-edge-removal.md). Existing explicit On/Off choices are retained; new scopes still require review before unattended enforcement.

**0.12.47 source update:** adds an opt-in updater for twelve explicitly registered Windows ArtCraft portable apps. It verifies official stable x64 ZIPs, defers open apps, preserves local settings/recovery files and keeps prior versions. A separate Craft-only command supports explicitly configured sign-in checks. Registration and a verified initial manifest are required; the option does not install apps or create a sign-in task. [Setup and limits](docs/CraftUpdates.md)

Saved automation continues past proven local control failures, rechecks late app-version registration without reinstalling, and applies approved Windows security update recommendations with fresh installation-history verification. Remaining recommendations show **Apply / Install / Open / View** and the actual outcome. [Automatic fixes and installation](docs/automatic-remediation.md).

The **0.12.27** release introduced an opt-in repair for [explicitly approved Python relocations](docs/PYTHON-RELOCATION.md) rejected by Windows Installer with error 448. It checks the exact package, owned installer evidence, saved source/target and junction fingerprint, then uses administrator access to re-apply identical junction metadata. All path components must also resist replacement or security changes by other accounts; unsafe parent permissions require a separate review. A separate process verifies the path with RedirectionGuard enforced before the normal updater can proceed. Files stay on their existing drive; permissions and security protections are preserved. A failed repair skips that package while other eligible updates continue. Existing saved choices remain unchanged; new repair authority requires an exact approved mapping.

Auto Continue retains the 0.12.24 fixes: cleanup totals and the earlier virus-scan outcome stay visible through the follow-up, measured follow-up transfers are added once, and raw verification data sits behind **Show details and logs**. Finished driver searches distinguish offers needing saved approval from deferred installation. An unchanged offer that failed in the same parent run is skipped in its immediate follow-up; fresh later runs can retry after prerequisites are repaired. Applicable driver offers require a connected matching device, recovery backup, saved approval and actual post-install verification. Downloading an installer is never counted as installation.

Update approval and restart compare the same validated effective settings, including existing defaults omitted from an older saved file. The original preferences file remains bound by its exact byte hash and is not rewritten by the updater. If the approved effective choices change, including a changed default, cleanup stays paused for explicit review.

Optimus checks for an update before maintenance. A verified, single-use cleanup approval resumes the unchanged saved scope once after restart; an accepted update that fails leaves maintenance paused for explicit review. No-update, unavailable-check and explicit-decline routes can continue the normal launch review. Auto Clean cannot overtake a pending startup check. A red **STOP** on the main window and progress headers immediately blocks new work, requests cancellation and closes Optimus after outstanding operations are accounted for. Native system/vendor installers may need to finish safely; STOP does not claim they were killed. [Startup and STOP](docs/startup-and-emergency-stop.md)

GitHub updates verify the restarted window and preserve saved choices. App updates confirm the installed version after the installer exits. Individual failures with confirmed terminal outcomes allow the next eligible update to proceed. After a Windows restart, Optimus checks installer activity and can resume approved updates while holding the exact WinGet offer whose outcome remains unknown, including recorded timeouts. Driver installation rechecks current saved approvals and present device evidence. Update-only continuation runs the remaining saved scope without cleanup or debloat. [Update and restart verification](docs/github-update-restart.md)

The performance improvements from 0.12.12 reduce repeated work in process attribution, browser-cleaning checks, worker totals and the animated interface. Background sampling now costs less on Windows: the optional resource sampler reads each process's counters in one snapshot (about 1,990 ms down to 638 ms per sample with about 285 processes), and live metrics reuse adapter link reports for up to 30 seconds while the adapter list is unchanged (30.0 ms down to 11.6 ms per read). Traffic, CPU and memory are still read fresh every sample. Fresh process checks, file protections, truthful progress and saved choices remain in effect. Fixture timings do not establish a general PC speed gain. [Performance changes and measurements](docs/performance-efficiency.md)

The dashboard, main menu, Settings and Sandbox adapt to their window size. Larger windows grow text and controls, give all four worker cards equal space and show fuller details when they fit. Smaller windows retain readable text and vertical scrolling. The bottom panel keeps the gag animation, computer/network utilization and disk-buffer checks visible; Current processes, Stage log and raw verification data collapse behind Details. Full-screen controls support F11, and Escape restores the previous size. Resizing does not save preferences or expand approved actions. [Responsive layout](docs/responsive-layout.md)

Windows privacy checks read the selected controls together in one PowerShell session. Each change still keeps its own recovery record, checks the original value immediately before writing and verifies the result afterward. Repeated identical worker status updates also avoid unnecessary stylesheet work. Neither change disables security checks or changes saved privacy choices.

**Next now acknowledges a skip immediately**, with local cancellation for that worker. Cleanup stops between files and preserves remaining files. Windows Update searches/downloads use the supported abort request and wait for their terminal result. Active app/vendor and driver installers finish safely before the queue advances; Next does not forcibly kill installers or remove unknown-outcome records. The virus scan has its own navigation control. Cancelling its Optimus client can leave Defender scanning under Windows policy. [Worker layout and skip behavior](docs/worker-layout-and-skip.md).

The deleted-versus-downloaded bar separates confirmed logical file bytes from reported download activity and observed free-space change. Current-item download/install percentages reset independently; providers with no trustworthy percentage remain indeterminate. Completion retains verification evidence rather than treating a launcher's exit as proof of success.

**Installer-download cleanup starts on** and is editable in setup/Settings. Eligible Windows WinGet updates use a private per-attempt workspace; cleanup removes only tracked disposable payloads after verified successful installation, descendant exit and no pending restart. Generic/unknown installers, failed or uncertain attempts, personal Downloads, logs, rollback data and Windows-managed driver/update caches stay outside that cleanup. Windows sign-in registration also verifies system-volume headroom and owned task persistence. [Payload cleanup](docs/update-payload-cleanup.md) · [Startup safeguards](docs/startup-persistence.md)

The optional toolkit adds bounded application caches, folder-growth history, measurements, recovery-data retention, workload-aware starts and update continuation revalidated after a user-initiated restart. New scopes start off. The separate **low-space cleaning** trigger reuses selected temporary/cache categories and existing age, workload and installer limits while the approved app session is open; it remeasures between batches and cannot guarantee the target will be reached. Windows DISM/SFC repair needs its own explicit action. Experimental Ollama resident completion requires exact supported WinGet/Inno and installed-runtime proof; a passive observer stays until that runtime exits, and unknown descendants retain normal installer waiting. [Toolkit setup](docs/maintenance-toolkit.md)

## Main controls

- **1 click Optimize and debloat** runs the modules selected in Settings. A live window shows actual completed-stage percentages, the current operation, process information and a detailed activity log. Cancellation stops at a safe boundary.
- **Restart optimization** is the green progress-header button. It queues one fresh run, waits for active work to finish safely, then checks the current setup and saved choices. Closing the window or choosing STOP cancels the queued restart.
- **Settings** contains Low/Standard/High cleanup presets, individual removal choices, priority/affinity controls, optional background analysis, the full maintenance tools and appearance settings.
- **Sandbox** opens an editable working copy of the full source. Save, version history, Revert and Original version are available. **Restart Optimus** validates the saved Python source and starts that version; the current app remains open if the new interface does not report ready.
- **Revert** opens recorded changes and supported recovery choices. Review selected changes or all available undo actions before applying. Permanent deletions and actions without a supported recovery path remain clearly marked.
- **STOP** is the red header control for stopping Optimus and exiting. It prevents further tasks immediately, cancels supported work and waits for active native operations and their result records. It does not close unrelated applications or discard unsaved Sandbox edits. [Stop behavior](docs/startup-and-emergency-stop.md#stop-and-exit)

![Revert history example using disposable test records](docs/optimus-revert.png)

New installations start in Full Optimization, with the separate Windows removal groups and reappearance checks selected for review. Setup displays the concrete selected consumer packages and browser categories before saving. Windows App remote access and Bing Wallpaper remain protected. Existing configurations keep their saved individual choices; choosing Full applies its preset once, and later changes are retained. Existing Codex priority watchers are left unchanged. If you previously enabled background analysis in the saved configuration, it resumes at that saved interval when the interface reopens. Scheduled/command-line audits do not start background analysis.

## First-start questions and automatic maintenance

![Optimus first-start questions](docs/optimus-setup.png)

The setup opens on the first normal GUI launch. It covers Health Check, Custom Clean, Uninstaller/debloat, Duplicate Finder, personal OneDrive review, Performance Optimizer, Startup Manager, Software Updater and Driver Updater. Cancel keeps your existing settings. **Save choices** stores the reviewed selections; **Run selected maintenance now** is a separate opt-in for the main workflow. Saving the checked background app-removal option also enables its own future checks, even with Run now unchecked or the GUI closed; turn that switch off for manual-only removals. Rerun the questions from Settings at any time.

Use **Select all** or **Clear all** for cleanup, debloat and performance options, or for the eligible entries in loaded startup, software and driver lists. Load an inventory first; software selection uses Selected mode, and hardware selection uses matching-device mode. The buttons do not accept agreements, grant automatic-change consent, change cadence or start maintenance. Changes to selected entries clear the related consent so you can review the new scope before saving. Existing 100-entry approval limits and the 2048 unique hardware-rule limit remain in effect; excess entries stay unchecked and the status explains why.

Custom Clean includes separate choices for caches, browsing history, cookies/site sign-ins and Chromium download-list records. Select which supported browsers to include and any cookie domains to keep. Each open browser gets its own Yes/No prompt during maintenance: **Yes** requests a normal close and cleans the selected data once every process exits; **No** skips that browser for this run. Optimus never force-kills a browser. History/cookie cleanup uses private database backups and excludes passwords, bookmarks and downloaded files; those backups retain the original records and are not secure erasure.

In **Settings → Performance → Process cleanup harness**, scan all process inventory rows and inspect measured resource use, parent/launch evidence, program ownership and protection reasons. Choose exact eligible actions, then **Clean up selected**. Supported harness actions pause a verified process or disable a freshly revalidated startup registration; they do not delete programs or guess that an old/high-memory process is unnecessary. Resume paused apps and supported startup History provide recovery. A read-only `--process-scan --output <folder>` harness export is available for local analysis, including Codex.

The command-line `--output <folder>` option selects the report destination for read-only audits, process scans and saved-run verification.

Choose manual operation, each Optimus startup, daily, weekly or calendar-month cadence while Optimus is open. Daily/weekly timing is measured from the last attempt, including failures, to avoid repeated installer attempts. These general maintenance modes do not install a background Windows service or run when Optimus is closed. The separately approved **Automatically remove selected apps again if restored** task checks returning apps at sign-in, every 15 minutes and after successful Windows Updates, even while the GUI is closed. It is independent of the main window's **Launch at sign-in** toggle; turn off automatic removal to revoke this task. Its administrator-protected action captures fixed native code and the reviewed scope at Save, with current consent checked at runtime. Re-save reviewed settings after updates to refresh it. Privacy controls apply during Auto Clean; an idle manual GUI launch does not start removals. [Reappearance checks, registration status and limits](docs/office-edge-removal.md#edge-removal-and-reappearance-checks)

Your selected cleanup, curated removals and Codex priority profile can apply automatically. Software Updater offers review, selected exact WinGet IDs, or all supported installed WinGet applications. All-supported mode needs its own explicit saved approval; excluded IDs remain unchanged. Each apply uses a fresh recognized source-checked scan and verified package identity. Pinned, ambiguous, unknown-version and unsupported applications are skipped. Package/source agreements require consent. Vendor installers may require administrator permission or close applications; Optimus does not request automatic reboots.

Duplicate, cloud, startup and driver modules each offer review mode or a saved apply approval. Local recycling uses your chosen folders, oldest/newest keeper, minimum age and per-run count limit; a retained copy is revalidated before each recycle. Personal OneDrive recycling is bound to the verified drive and concrete folders you approve. It additionally streams candidate contents for SHA256 comparison, limited to 64 MiB per file and 256 MiB per run; unsupported or oversized comparisons are skipped. Files go to the corresponding Recycle Bin. The bins are not emptied unless you turn on **Empty the Recycle Bin/Trash each run** (on in Full Optimization). That stage runs before duplicate recycling, so files recycled in a run stay restorable until the next run; emptied items cannot be restored.

Startup automation disables only the exact registrations you selected, with their saved command/location/fingerprint still matching; it keeps recovery records. Driver automation can install exact approved update IDs/revisions or future Windows Update drivers matching the approved hardware ID, provider, class and date floor. Load present hardware in matching mode to approve eligible devices even when no update is currently offered. Hardware coverage distinguishes available offers, device problems, incomplete scans and no offer; no offer does not establish that the installed driver is the newest available from the manufacturer. Compatible hardware IDs can identify multiple devices of the same model. Quiet installation requires an already elevated Optimus session, current metadata and a successful driver export first. Pending-reboot, unknown-behavior, changed or unverified candidates are skipped. Updates with known potential input are attempted only after quiet mode and suppressed source prompts are verified. Drivers that cannot support [Windows quiet installation](https://learn.microsoft.com/en-us/windows/win32/api/wuapi/nf-wuapi-iupdateinstaller2-get_forcequiet) remain for review. No automatic reboot is requested.

Each approval is optional and can be revoked by turning its module off or choosing review mode in setup. Revocation stops future changes; it does not restore items already recycled, disabled or installed. Use the Recycle Bin, History/startup restoration, Windows driver rollback or saved driver exports as applicable. Arbitrary app uninstalls and service changes still use their individual tools. Cloud connection is an explicit account action; cancelling the maintenance questions does not undo a connection you initiated.

The completion window records actual per-stage results, exclusions and failures. Pause automatic maintenance by choosing **Manual** in setup. Background resource sampling has its own saved On/Off choice.

**Auto continue — apply available fixes** applies only the displayed supported security corrections and remaining approved updates, with fresh checks and final verification. A separately saved automatic-continuation choice allows one follow-up per completed run. It does not repeat cleanup/debloat, approve threat removal, install vendor-only recommendations or request a reboot. Closing results never approves a fix. [One-click behavior](docs/ONE_CLICK_COVERAGE.md)

## Detailed guides and manual tools

| Area | Guides |
| --- | --- |
| Worker results and saved choices | [App policies/controls](docs/APP_POLICIES.md), [install/uninstall progress](docs/install-uninstall-progress.md), [worker layout/skip](docs/worker-layout-and-skip.md) |
| Cleanup, privacy and storage | [Office, Edge and protected Windows App](docs/office-edge-removal.md), [other removal choices](docs/REMOVAL_OPTIONS.md), [cache/storage/retention](docs/cleanup-storage-toolkit.md), [installer payload cleanup](docs/update-payload-cleanup.md) |
| Automation and measurements | [Maintenance toolkit](docs/maintenance-toolkit.md), [performance diagnostics](docs/performance-diagnostics.md), [read-only performance script](scripts/Read-OptimusPerformance.ps1) |
| Updates and recovery | [Self-update](docs/SELF_UPDATE.md), [startup persistence](docs/startup-persistence.md), [update-only continuation](docs/update-continuation.md), [update recovery](docs/UPDATE_RECOVERY.md), [additional package updates](docs/additional-package-updates.md) |
| Security and advanced choices | [Defender scan/threat review](docs/antimalware-scan.md), [speed enhancements/compatibility](docs/SPEED_ENHANCEMENTS.md), [one-click coverage](docs/ONE_CLICK_COVERAGE.md) |
| Complete reference | [User guide](docs/USER_GUIDE.md), [feature matrix](docs/FEATURES.md), [platform matrix](docs/PLATFORMS.md), [comparison/roadmap](docs/COMPARISON-2026-10.md), [release history](https://github.com/Ag3nt47/Optimus/releases) |

For read-only local reports, use `Optimus.exe --process-scan --output <report-folder>` or `Optimus.exe --toolkit check --output <report-folder>`. `--toolkit status` reports saved toolkit choices. These commands do not approve cleanup, installation or Windows repair.

Extra file tools and recovery are manual tools in Settings. Browser-backup expiry needs separate approval for the loss of undo. Encryption preserves the original file; overwriting is irreversible and cannot guarantee physical erasure on SSDs, snapshots, cloud copies or backups. Windows recovery can export/hash-check supported driver packages, request guarded exact-device rollback and list/create/delete reviewed restore points; applying System Restore opens the native wizard. Selective registry repair covers only missing local executable targets in current-user App Paths, with backed-up removal and guarded restore; wholesale registry cleaning is unavailable.

The existing Desktop `Specialized Computer Management/Remove-Edge.ps1` integration is optional and only appears for an exact recognized user-owned script. Preview and script-hash verification precede its own visible administrator/typed-confirmation flow; its forced removal/policy effects do not have complete undo. It is separate from the supported Edge removal action. [Removal and recovery limits](docs/REMOVAL_OPTIONS.md)

Optimus is an independent implementation, not a patched CCleaner executable or a claim of identical vendor catalogs, cloud integrations or native algorithms. The locally bundled dancing raccoon has its own [third-party asset notice](src/optimus/assets/RACCOON-NOTICE.txt); it pauses while hidden/minimized and honors reduced motion.

## Standalone Angerona cleanup

The MIT-licensed [Angerona Disposable Cleanup](tools/angerona-cleanup/README.txt) is maintained in [tools/angerona-cleanup](tools/angerona-cleanup) with native Windows PowerShell 5.1 tests. Its [independent 1.1.0 release](https://github.com/Ag3nt47/Optimus/releases/tag/angerona-cleanup-v1.1.0) provides the standalone source archive. See its README for installation, Windows consent prompts, cleanup scopes and recovery limits.

To stop the running app safely, use `Optimus.exe --safe-stop`, or run the packaged `source\scripts\Safe-Stop-Optimus.ps1`. Source checkouts pass the installed path with `-Executable`. Exit code 0 acknowledges the stop request; it does not mean every operation has already finished. Active operations are allowed to return and save their outcomes. Unknown native outcomes remain recorded and block retries.

## Build from source

On macOS or Linux:

```sh
python3 -m venv .venv
. .venv/bin/activate
python tools/install_build_dependencies.py
python -m pip install -e . --no-deps
python tools/test_native.py
python -m optimus
```

Build on the operating system and CPU architecture you intend to distribute:

```sh
python tools/build_native.py
```

This produces the native application under `dist`, includes the editable public source and dependency licenses, runs read-only packaged checks, and writes its platform archive to `release-assets`. The macOS archive preserves application/framework symlinks; the Linux tar archive preserves executable permissions. Linux builds target glibc 2.35 or newer and require desktop graphics libraries. See [the build and platform notes](docs/PLATFORMS.md).

Install Python 3.12, then run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[build,test]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m optimus
```

For a faster local run, `.\.venv\Scripts\python.exe -m pytest -q -n auto --dist loadfile` runs test files in parallel (about 20 minutes instead of 47 on an 8-thread PC); a few timing-sensitive update and low-space tests can fail under that load, so CI and release checks stay serial. `Install-Source.bat`, `Start-Optimus.bat` and `Build-Windows.bat` provide the same basic workflow. The complete Windows CI gate also runs `python tools/critical_review.py --output test-artifacts/critical-review` and the `tests/Test-*.ps1` engine fixtures listed in `.github/workflows/windows.yml`. Exact dependency versions used for the release build are in `requirements-build.txt`.

To build the portable executable:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --onedir --name Optimus --icon src/optimus/assets/optimus.ico --paths src --collect-all optimus --collect-submodules psutil --add-data "LICENSE;." --add-data "NOTICE;." launch.py
.\.venv\Scripts\python.exe tools/normalize_bundle.py --bundle dist/Optimus
.\.venv\Scripts\python.exe tools/package_source.py --source . --destination dist/Optimus/source
.\.venv\Scripts\python.exe tools/package_licenses.py --source . --destination dist/Optimus
```

The build normalization step checks Qt's required Windows ICU symbols and removes only a recognized conflicting ICU library collected from the build PATH. It refuses unknown dependencies and never changes Windows system files.

The `source` folder is required for the Sandbox editor. Saved source executes with the current Windows account's permissions after an explicit restart; the editor is a source workspace, not an operating-system isolation boundary.

## Data and recovery

macOS stores its local state under `~/Library/Application Support/Optimus`. Linux uses `$XDG_STATE_HOME/optimus`, defaulting to `~/.local/state/optimus`. macOS source and license payloads are contained within `Optimus.app/Contents/Resources`. The following relocation example uses Windows paths; a native relocation target must be an ordinary absolute path on that platform.

User settings, reports, operation journals, browser rollback copies and source history use `%LOCALAPPDATA%\Optimus` by default. A relocated installation can place `Optimus.location.json` beside `Optimus.exe`, with exactly `{"schema":1,"data_dir":"D:\\OptimusData"}`. The target must be an ordinary absolute local folder. Invalid, indirect or oversized configuration is rejected; it never silently falls back to another folder. Sandbox restarts use the original installation location too. Machine-specific location files are excluded from public downloads. They are not uploaded by Optimus. Cleanup permanently deletes the previewed cache files; duplicate removal uses the Recycle Bin. Application uninstalls and all debloat operations are not universally reversible. Each removal plan describes its recovery route.

No runtime reports, browser databases, machine inventories, credentials or proprietary CCleaner files are included in this repository. Network access is used by explicitly requested update and cloud operations.

## License

MIT for Optimus and the adapted Angerona presentation code. See [LICENSE](LICENSE) and [NOTICE](NOTICE) for third-party licenses. PySide6/Qt retain their own licenses.


