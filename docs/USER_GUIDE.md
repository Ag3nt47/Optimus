# Optimus user guide

Optimus is a local desktop maintenance application. Its main controls are **1 click Optimize and debloat**, **Settings**, **Sandbox**, and the red **Revert** button. Revert lists recorded changes and offers specific or all-supported undo after review; irreversible changes remain labeled. The settings window holds the detailed tools.

## Start with your configuration

Every normal launch first checks GitHub for a newer stable Optimus release. An available supported update offers **Yes — update then Auto Clean**, **No — continue current version**, and **Adjust settings**. Yes displays and approves the saved cleanup summary, verifies and updates Optimus first, then restarts before cleaning with those exact unchanged choices. Incomplete setup still opens setup and requires fresh review. No, no update or an unavailable check continues the normal launch review. macOS/Linux releases offer a manual native download. See [startup updates](SELF_UPDATE.md).

Normal launch review asks **Auto Clean** or **Adjust settings** (default). Read the saved removal and file/browser summary. Closing the warning pauses automatic work. New users finish setup, then review the updated summary before cleaning. Opening Settings or changing maintenance scopes pauses automatic work until reviewed again. Read-only commands and smoke tests do not show this dialog or apply maintenance.

**Exception: explicit unattended approval.** Enable **Auto clean with these settings** in setup/Settings and save to approve immediate sign-in/launch maintenance without Optimus questions. This forces startup cadence and sign-in launch. Choose Skip open browsers or Close gracefully; graceful closing can lose unsaved browser form state. Manual-only findings stay in results. New or externally changed scopes invalidate approval; Windows administrator consent and supported quiet-installer requirements remain. Disable this option to return to the launch warning.

See [all removal, cleanup and privacy options](REMOVAL_OPTIONS.md). Smart Cleaning, browser-exit cleanup and Opera start off. Smart controls live in **Settings → Smart cleaning**; **Workers**, **Recovery** and **File utilities** expose the additional tools. Monthly cadence uses local calendar months with end-of-month clamping while open; it is not a closed-app service.

Open **Settings**, select **Settings** in its sidebar, and review **One-click configuration**. New installations select Full Optimization and maintenance on each app startup. Review and save setup before the first run. Full chooses age 0 for all eligible temporary files, browser cache/history/cookies/download-list cleanup, the displayed consumer-package list, update checks, Windows privacy preferences, Defender quick scan and final process/security recommendations. Selecting Full applies its preset once; saved exclusions, scopes and later individual changes remain in effect. Microsoft 365, Outlook and Edge keep their own individual controls.

Choose the intensity and the individual modules you want:

| Intensity | Cleanup age selected by the preset | Additional behavior |
| --- | --- | --- |
| Low | 30 days | Conservative cleanup. The workflow enforces at least 30 days. |
| Standard | 7 days | Uses your selected modules and age setting. |
| High | 1 day | Uses your selected modules; it does not automatically enable application removal or change security settings. |

The Codex profile is optional. Leaving it off preserves existing process priorities and external priority watchers. Higher priority changes CPU scheduling; it does not create more processing capacity or memory.

**Speed enhancements** in Settings can apply eligible native power preferences automatically during Optimize, or run separately with Review, Apply now and recorded Restore controls. Full mode selects it once; existing saved choices remain editable. Windows also provides separate advanced choices for WinGet's non-security compatibility mode and legacy unsupported-CPU media preparation. Their exact behavior and script commands are described in [Speed enhancements and compatibility](SPEED_ENHANCEMENTS.md). A policy change does not mean a patch or OS upgrade was installed.

Save the configuration, return to the main window, and use **1 click Optimize and debloat**. Its progress window shows the actual current stage, description, worker/process information, log, and completed-stage percentage. A completed percentage does not mean every individual item succeeded: read the returned results, skipped items and failed stages.

Opening or restarting Optimus no longer runs a separate driver, app, virus/spyware, Zero Breach or tracker pass. Use the normal Auto Clean workflow or the existing manual tools. A saved on-launch Auto Clean cadence still runs once per app session after its normal review/approval; other saved schedules remain unchanged. Legacy startup-only preferences do not start work. Existing startup-result labels remain readable in saved reports.

When applying follow-up updates, Optimus checks current Windows restart readiness before starting an installer. An earlier read-only security snapshot does not keep updates blocked after Windows has cleared that state. A currently pending or unverifiable restart, insufficient current disk space and unresolved installer outcomes still require review.

**Cancel after current stage** requests a stop at a workflow boundary. A stage already applying changes must finish; cancellation does not roll back earlier stages.

After a scan/cleanup finishes, **Auto continue — apply available fixes** shows the automatic actions available from those results. Clicking it approves that displayed batch for this attempt, without a Yes/No prompt for each supported security correction. Remaining software, Windows security and driver updates retain the scopes, exclusions and licence approvals you already saved; each updater refreshes its offers before installing. The follow-up has its own progress, cancel control, saved journal and outcome verification. It does not repeat file cleanup or debloat. Closing results or pressing Escape applies nothing.

Automatic security corrections can enable supported Defender real-time protection, enable disabled Windows Firewall profiles, update Defender signatures and request standard remediation of Defender-confirmed threats. Administrator access and Windows security policy still apply. Restart decisions, unsupported/vendor-only patches, missing update approvals, and newly suggested programs remain manual items. A process appearing in a scan does not authorize pausing or uninstalling it. On macOS/Linux, Auto continue uses approved native package updates; native security settings, Apple OS-update approvals and independent driver decisions retain their native review paths.

For unattended sign-in maintenance, select **Auto clean with these settings**, save the reviewed scope and choose the open-browser policy. It enables sign-in launch and startup cadence. Keep the administrator-request switch enabled if protected work is required; Windows still requests normal consent. With unattended mode off, launch review and individual browser close-or-skip questions remain. Updates always retain their separately approved scopes and agreements. Settings can check and repair the owned sign-in entry.

The completion window also shows **maintenance observations**: before/after CPU, available memory and disk free space, plus enabled supported startup entries added, removed or changed since the last complete baseline. The first complete inventory establishes that baseline. Unavailable or partial observations remain labelled, and no startup entry is disabled by this comparison. Concurrent applications affect these measurements, so they are distinct from verified deleted bytes and are not proof of a speed gain.

When TEMP has moved, **Original user temporary files** separately covers the previous LocalAppData temporary folder. Full selects it when you choose that preset; existing saved scopes are preserved. Active, locked, changed, linked and unavailable files retain the existing cleanup protections.

`Optimus.exe --startup-probe` initializes and inspects the interface without UAC, setup, automatic maintenance or saved background sampling, then exits. A real Sandbox restart remains a normal app session and follows its saved behavior.

## Security, privacy and legacy support

Full can request administrator access at normal app startup. Approve the Windows UAC prompt once for that session; denial keeps standard access. You can disable the request in setup or Settings. Read-only CLI reports, build smoke checks and source-restart readiness checks never request UAC.

Privacy controls cover advertising ID, tailored experiences, recognized content-delivery/suggested-app preferences, optional diagnostic collection and supported app diagnostic access. Exact prior values are journaled with guarded restore support. Some controls require administrator access or supported Windows editions; missing/version-dependent preferences are reported rather than invented. Required diagnostics, security cloud protection and third-party app/account data sharing are separate. No universal exfiltration-blocking claim is made.

A Defender quick scan requires its verified active provider and administrator access. Results come from Defender; names, memory use and network traffic do not classify ordinary apps as spyware. At completion select security recommendations and answer Yes/No for each supported fix. Antivirus providers are rechecked before changing Defender or firewall state. MITRE ATT&CK links identify limited mitigation mappings (M1049, M1037, M1051), not comprehensive coverage or certification.

Windows Security/Critical patches use the Windows-configured update service. Installation requires saved scope and Microsoft agreement acceptance, administrator access, fresh exact revisions, quiet-install eligibility and no unresolved restart/installer state. Interactive, ambiguous or changed offers are deferred. A reboot-needed result stops further installations; Optimus never reboots Windows automatically. Windows can retain independent update/restart policies.

The vendor/legacy report includes official manufacturer routes and a small reviewed source catalog, including Microsoft Update Catalog, third-party 0patch and community Legacy Update. Product-family matches are hints, not compatible patch offers. 0patch post-end-of-support coverage needs the provider paid license; Optimus does not include it. Unknown apps, discontinued devices, BIOS/firmware and unofficial patches require exact build/hardware/signature/provenance/rollback review. No arbitrary community driver, root certificate, test-signing mode or modified Windows component is installed automatically. No offer is not proof that a device is current or unsupported.

## Use the detailed tools

**Dashboard** reads current Windows resource, storage, startup and program information. Low free space and high memory usage are observations to investigate, not a claim that every background process is unwanted. Process working sets can include shared pages, so adding them together can overstate unique physical memory use.

**Cleaner** lets you check categories, choose a minimum age, and preview individual file paths, sizes and ages. Review the list before choosing **Delete reviewed files** and typing the confirmation phrase. That action permanently deletes eligible listed cache files. The engine rechecks identities and skips changed, protected, redirected or in-use paths. Active browser caches are skipped. History, cookies, saved passwords and bookmarks are outside cache cleanup. Optional categories also include user error reports, Windows crash minidumps and NVIDIA/AMD shader caches. New categories stay off until selected. Keep diagnostics while troubleshooting; cleared shaders rebuild and can temporarily cause longer loading or stutter.

**Browser privacy** offers a separate record-count preview for supported browser profiles. Close the browser and its background processes, select the categories you want, and optionally list domains whose cookies should remain. The keep rule includes their subdomains. Clearing cookies can sign you out; clearing the download list does not delete downloaded files. Passwords and bookmarks are preserved. The apply step creates a private database backup, and the panel provides a separately confirmed restore operation. A restore can be refused if files have changed since the operation. Firefox download-list clearing uses the browser's native controls rather than the direct engine.

**Performance** includes a Programs slowing down PC measurement. It samples multiple intervals, groups exact executable paths and explains sustained CPU, process I/O and high-memory contributors when system RAM is under pressure. Repeat the measurement while the slowdown occurs. I/O counters include cached/device activity; RAM sums can count shared pages. A short sample does not prove a program is unwanted or old. New/inaccessible process counters are marked unavailable rather than assumed idle. Select a measured application to inspect its processes and use the protected manual controls. No application is stopped automatically by this diagnostic. The process table also shows process identity, executable path, memory, CPU, priority, logical CPU cores and I/O counters. Select **Full process details** for additional ownership and launch evidence. Parent-process and startup matches are evidence; Windows does not always expose the original reason a program was launched.

Use priority and affinity changes for a selected application only. Essential Windows and security processes are protected. **Pause selected app** suspends one eligible application process; it can become unresponsive and its committed memory is not automatically freed. Use **Resume paused apps** when finished. Codex and other protected process families can have stricter pause rules than priority rules.

Background analysis starts **OFF**. Turning it on enables a read-only sampler at the selected interval, from 2 to 60 seconds. The first CPU and I/O sample establishes a baseline. You can turn sampling off independently of the application's other tools. The one-click workflow starts it only when that module is enabled in configuration.

**Startup** manages supported Run registrations and Startup-folder shortcuts. An entry's presence is different from Windows' separate Startup settings approval state. Disable an optional entry to keep the application installed. Enable, disable and delete operations create supported restore records; protected entries are excluded.

The Startup tools also include **Services** for supported third-party services. Administrator access is required for changes. Protected and unknown service entries cannot be changed. **Stop** affects the currently running service; **Manual** and **Disabled** change its startup mode and do not stop an instance already running. Running dependent services cause a refusal rather than an automatic dependency shutdown. Review the recorded result and use **Restore/history** for supported prior-state restoration.

**Applications** inventories installed programs and opens the supported Windows uninstall workflow for your selection. Deleting an executable or program folder is not an uninstall method. Program removal may affect application data and is not generally reversed by an Optimus settings record.

**Updates** checks the Windows Package Manager catalog. Review a candidate and update its exact package ID. In the setup questions, load current updates and select applications, or explicitly approve all supported installed WinGet applications and enter any excluded IDs. All-supported approval is separate from agreement acceptance; existing selected-app approval never expands automatically. Fresh recognized scans and a verified pin inventory are required for unattended installation. Pinned, unknown-version, ambiguous or unsupported applications are skipped. Source agreements, catalog coverage, network access and individual installers affect availability and results. Programs outside WinGet coverage still use their own updater or official publisher.

The Updates page and setup also offer [persistent app rules](APP_POLICIES.md). Each exact app has an Updates choice (Follow global, Always update, Always ignore) and an App presence choice (Keep current state, Keep installed, Keep uninstalled). Keep uninstalled also ignores updates. Save the reviewed rules and agreement consent; the Software Updater master switch must be on for them to run. Rules start empty. Changing them requires a fresh launch/unattended scope approval. Removing an app can affect its data and is not a settings undo.

**Registered ArtCraft apps (Windows):** in Software Updater, enable **Keep my registered Craft apps up to date (closed apps only)** and save the reviewed choices. The Software Updater master switch must also be on. This separate opt-in checks an already registered twelve-app portable suite during maintenance; it does not install or discover apps. Official stable Windows x64 ZIPs must pass SHA-256 and size checks. Open apps wait for a later check; settings/recovery files and prior app directories are retained. A separately configured sign-in task can run `Optimus.exe --craft-updates-only` without the interface or other maintenance, subject to the same saved switches and exact registration. Checking the option does not create that task. See [registration, supported apps and recovery limits](CraftUpdates.md).

Worker cards have **Back (←)**, **Next (→)** and **Cancel item (×)**. Back shows earlier results. While browsing results, Next moves forward to the live item. At the live item, Next requests a skip; Cancel requests cancellation of that item. Neither button force-stops an installer. Pending operations retain their worker and installer slot until a known outcome is saved. Retry earlier work through a fresh reviewed run. Completed changes stay in results; use Revert for the specific undo operations it supports.

**Drivers** separates installed-driver inventory from available Windows Update candidates. **Scan available driver updates** queries Windows Update Agent. Select a single title and revision to install after administrator access and explicit confirmation. **Back up installed drivers** exports supported third-party driver packages with Windows `pnputil`. Device settings and inbox Windows drivers may need other recovery methods. Hardware coverage inventories present devices, problem codes, installed signed-driver details and available exact hardware-ID-matched Windows Update offers. An incomplete scan or no offer is reported honestly; neither proves the installed driver is the latest. Official hardware/OEM support links are provided for vendor-only updates and missing metadata. In setup matching mode, load installed hardware to approve future eligible updates even without a current offer, subject to the same hardware/provider/class/date checks. Windows Update, Device Manager and manufacturer tools remain available; Optimus does not maintain its own universal vendor-driver catalog.

**Disk analyzer** measures a selected local folder and shows large folders, files and file types. Scans are bounded and report incomplete coverage and access failures. Junctions, reparse points and online-only placeholders are skipped. File lengths are logical sizes; hardlinks, sparse files and shared storage can make a sum differ from reclaimable disk space.

**Duplicate finder** compares eligible local file contents using SHA-256. It offers a confirmed single-file Recycle Bin action, with identity and retained-copy checks. Equal contents do not establish that a file is unnecessary. Protected application/system locations and hardlinked names have additional restrictions.

**Debloat** provides curated optional-app actions. Preview an action, read its scope and recovery information, and check only the concrete targets you want. Nothing is selected by default. The apply step uses a typed confirmation and only the checked IDs from that preview. Microsoft 365 consumer apps, desktop Office, new Outlook, Edge and an optional existing Desktop Edge script are separate actions with different effects. An external script keeps its own visible administrator and typed-confirmation flow. Bing Wallpaper is protected from debloat. Store components, security software, frameworks and shared WebView2 are also preserved by the curated app groups.

Packaged maintenance uses native Windows PowerShell module locations, so a host application's inherited module path does not prevent Windows security modules from loading. This does not change your system or user environment settings.

**Registry review** is limited to supported current-user App Paths registrations whose local executable target is missing. Scan, inspect one concrete entry, and use the selected-entry removal only if you recognize it as obsolete. A missing target is evidence, not proof that the registration is unused. The tool revalidates a fresh preview and saves raw value types and security descriptors before removal. Supported restoration is available through History. It does not perform wholesale registry cleaning or remove system-wide COM, installer or shared-DLL registrations.

**Cloud drive** is an optional personal OneDrive integration. It requires your own Microsoft public-client application registration and device-code sign-in; Optimus does not supply another application's client ID or ask for your Microsoft password. Configure an application that supports personal accounts and the delegated permissions described by the panel. Tokens are encrypted for the current Windows user.

Manual cloud scans read metadata, not file contents, and do not hydrate local placeholders. Size plus a provider SHA-1 or QuickXor hash identifies a candidate group; it is not a collision-free byte comparison. A reviewed action recycles one file after checking its identity and an observed retained copy. Recovery uses the personal OneDrive website Recycle Bin. Business/shared drives, SharePoint, Google Drive and Dropbox are not supported. Real account connection is optional and is not exercised by the offline fixture tests.

**Schedules** creates read-only daily audit tasks for your Windows account. Times use the computer's local clock. It does not schedule destructive cleanup, application removal or updates automatically.

**Restore/history** shows recorded operations and the available supported setting restores. Read the operation's result and recovery information: cache deletion, app removal, browser database rollback, file recycling and Windows driver rollback have different recovery paths.

## Administrator access and appearance

Use **Settings > Appearance and Windows tools > Restart as administrator** for a system-wide action that needs elevation. The elevated window is a separate process; the current window stays open. A read-only inventory can be useful in a normal user session even when some protected details are unavailable.

The appearance page contains the Angerona-derived dark themes and reduced-motion control. The interface uses real-content reveal and reverse-close transitions, and swirling stars pause while the main window is hidden or minimized. Windows' reduced-motion preference is also respected.

**Minimize** uses the native taskbar or Dock. Closing the main window exits Optimus, as do the tray's **Quit Optimus** and settings **Exit Optimus** controls. Active operations must finish or reach a cancellation boundary before exit. Finish or cancel setup and finish or close post-optimization recommendations first. Unsaved Sandbox edits prompt before exit.

## Edit the source with Sandbox

**Sandbox is an editable source workspace, not an operating-system isolation boundary.** Saved code runs with the current Windows account's permissions after you explicitly restart it.

1. Open **Sandbox**. It seeds a separate working copy of supported source text, launchers, configuration and documentation. Existing working-copy edits are retained.
2. Select a file in the source tree. Edit it and use **Save** or Ctrl+S. Python files must parse before they are saved; this checks syntax, not runtime correctness. Other text formats need their own validation.
3. Use **Revert** for the previous saved content, **History** to choose a revision, or **Original version** to copy the packaged release version back into the working copy. Replacing a file retains its previous version. Up to 50 saved revisions per file are kept.
4. Choose **Restart Optimus** to use the saved working copy. All saved Python source is checked first. A new process must report the expected readiness marker within the restart window; the current app remains open if that does not happen. Every Optimus operation must finish before restart, including a Windows request that remains pending after a timeout.
5. Use **Export project** to copy editable source to an empty destination for work in another editor or a normal development checkout.

The release source and the working copy remain separate. Restoring an original file changes the working copy; it does not alter the installed release. Indirect source, working-copy and history paths are excluded to prevent following junctions outside their intended folders.

## Local data and useful boundaries

Settings, reports, operation logs, supported backups and Sandbox history live under `%LOCALAPPDATA%\Optimus`. Keep this data private: reports can contain executable paths, startup commands, device details and account/profile metadata. A browser rollback copy contains browser data and needs the same care as the profile it backs up.

Optimus does not promise a fixed performance gain. Use the measured results to choose what to change, then compare your normal workload. See [feature coverage](FEATURES.md) for the direct engines, Windows integrations and unsupported areas.
## First-start setup

1. Open Optimus using its Desktop shortcut. The setup questions appear once, including after upgrading from a version without setup.
2. Choose manual, every app startup, daily, weekly or calendar-month maintenance while open. An explicit unattended opt-in instead selects sign-in launch and startup cadence. These modes do not wake a closed app.
3. Answer the module questions. Previous saved values are shown for existing installations. Use Select all or Clear all for cleanup, debloat and performance choices, and for loaded eligible startup, software and driver lists. Custom Clean has independent browser cache, history, cookie and download-list choices, browser-family selections and cookie domain exceptions. Bing Wallpaper stays protected.
4. Choose review or automatic changes separately for duplicate files, personal OneDrive, startup registrations and drivers. Authorize each apply mode explicitly and read its scope in the final summary.
5. Software updates default to reporting. To authorize automatic installation, load and select exact WinGet packages, or separately approve all supported installed WinGet applications and set any exact-ID exclusions. Explicitly allow package/source agreements. Pins are preserved; unknown, ambiguous, unavailable or differently sourced packages are skipped or refused. Driver updates use the exact-update or installed-device/provider/date approvals described below.
6. Read the final summary. Save choices without starting maintenance, or explicitly select Run selected maintenance now.

Cancelling setup does not save configuration or run maintenance. You can reopen the questions using Run setup questions again in Settings. Existing manual tool panels remain available, alongside the main red Revert control for supported undo.

Bulk selection affects only the options or list next to its buttons. Software list selection is available in Selected mode; hardware selection is available in matching-device mode. Disabled, protected and informational entries are excluded. Existing approval limits still apply: 100 startup entries, software package IDs (including the advanced field), or exact driver revisions, and 2048 unique hardware/provider/class rules. The status reports when a limit leaves entries unchecked. Clear all clears the eligible checklist without deleting advanced package IDs or changing a policy. Approval and agreement checkboxes remain separate; changing checked entries clears their previous consent. Save choices is still required to store your selections.

Automatic attempts use the same progress window, cancellation boundaries and operation journal as the main Optimize button. A failed or cancelled attempt counts toward the selected interval; it is not automatically replayed every timer tick. Setup, open review windows, the source editor and active operations defer automatic starts. Choosing Manual disables automatic runs while retaining your module selections.
## Approve automatic changes once

Open Run setup questions again in Settings to change or revoke approvals. Upgrading from setup version 1 requires the new questions before automatic maintenance resumes. No new apply permission is inferred from the old scan/report settings.

- **Local duplicates:** choose specific folders, Keep oldest modified or Keep newest modified, the minimum age of files eligible for recycling, and a per-run count limit. Check the explicit recycling authorization. Each run obtains a new SHA256 scan, verifies the scope, retains a deterministic copy and revalidates before recycling. Incomplete scans or changed/unavailable retained files cause skips. Protected/system folders, links, placeholders and the last remaining valid copy are excluded by the engine. Nothing is permanently deleted as a fallback.
- **Personal OneDrive:** connect explicitly, enter a folder identity and use Verify folder to bind it to the actual personal drive and concrete folder ID. Approve only those listed scopes, a keeper policy, age and recycle limit. A changed account, unavailable connection or changed folder does not broaden the approval or launch sign-in automatically. Automatic comparison streams content for SHA256: at most 64 MiB per file and 256 MiB per run, without a local content cache. Oversized, unsupported, shared, moved or changed candidates are skipped. Temporary download URLs and access tokens are not written to results. Metadata/eTag checks occur again before conditional recycling; concurrent remote changes cannot be made atomic across two files.
- **Startup:** load current registrations and check the exact entries to disable automatically. The saved source, location, command and fingerprint must still match. New or changed registrations require a new setup selection. Already-disabled entries are left alone, and recovery records remain available in History/Startup. No registration is deleted. Bing Wallpaper and protected security/system entries are excluded.
- **Drivers:** scan current Windows Update candidates for exact revision approvals, or load present hardware in matching mode to approve future updates even when no candidate is offered today. Choose exact IDs/revisions or future updates matching the selected hardware ID, provider, class and minimum driver date. Compatible IDs can cover several devices of the same model. Explicitly authorize installation and agreement acceptance. Matching-mode checks also refuse an offered driver older than an identified installed driver, or an unverifiable installed-date comparison; dates do not provide complete vendor version ranking. Run Optimus as administrator once for that app session; automatic runs do not request elevation again. A verified recovery backup is required before installation: OEM export or a complete native-verified Microsoft inbox package/catalog snapshot. Inbox snapshots do not promise automatic restore; Device Manager rollback availability is checked by Windows. Approved drivers that can normally request input are attempted only with Windows Update quiet mode verified and source prompts disabled; unsupported quiet mode is reported for review without an interactive fallback. Unknown interaction metadata, mandatory-restart packages and pending-reboot cases are excluded. A requested restart is reported and deferred to you; Optimus never requests an automatic reboot. A known terminal per-driver failure is saved and the next eligible driver can proceed. Unknown or still-running installers, required restarts and shared safety failures defer later installs. Automatic backup exports only the matching installed OEM packages; unsupported or unverified package backups block their affected offers.

Saving without Run selected maintenance now stores the choices and postpones work to your selected cadence. Daily/weekly runs require Optimus to stay running; no maintenance service is installed. Setting a module Off or choosing Review stops future changes for that module. Revocation does not undo prior recycling, startup disabling or installation. Restore local/cloud files from their respective Recycle Bins, startup settings from supported history, and drivers using Windows rollback or the exported packages where supported.

Loading an inventory or connecting an account is an explicit setup action. Cancelling the questions preserves maintenance preferences; it does not reverse an account connection you separately initiated. Saved approvals are local to your Windows account. New scopes or device/provider identities require new approval; the same unchanged approvals do not produce another confirmation every run.



## Browser close and clean

Select the desired browser categories in the setup questions, then Save choices. History, cookies and download-list cleanup start off on an upgrade. Selected categories apply to the recognized profiles of the checked browser families. History and cookie records are cleared across all ages; the minimum-file-age setting applies to temporary/cache files. Cookie exceptions include the entered domain and its subdomains. Firefox download-list cleanup uses Firefox's own controls.

When maintenance reaches a selected browser that is running, it asks about that browser only. Yes asks all of its windows to close normally, waits for its processes to exit, and then cleans the chosen data. Save forms and downloads before answering. No skips that browser for this run while other selected browsers and maintenance stages continue. Close failure, cancellation, unknown state or reopening causes a skip; Optimus does not force-kill browsers. A hidden unattended run without a working prompt cannot authorize closure.

Cookies can sign you out. Passwords, bookmarks and downloaded files remain excluded. Privacy database changes require a private local backup and fresh schema, process and database identity checks. Backups retain the original data and consume storage; this is not secure erasure. Supported restore remains in the Browser privacy panel and refuses to overwrite newer browser activity. That panel also offers close/skip before its read-only preview; its separate Clear confirmation remains required.

## Process cleanup harness

Open Settings, Performance, then Process cleanup harness. Run a scan to collect the process list, sampled resource evidence, parent/launch relationships and installed-program/startup matches. Protected and inaccessible processes stay in the report; use the display control to include them in the table. Unknown ownership or launch reasons are labeled honestly. A helper/updater name or high RAM use alone does not prove that it is unnecessary.

After a complete scan, check the exact proposed actions you want and choose Clean up selected. Review the final action list before confirming. The harness can pause eligible current-user processes or disable exact unchanged startup registrations. It does not delete executable files, uninstall applications, stop Windows/security services or act on a new process that reused an old PID. Bing Wallpaper and protected process families are excluded. Pause can make an application unresponsive and does not guarantee its memory is freed; Resume paused apps and startup History provide supported recovery. Use Installed apps for the supported Windows uninstall route after reviewing a program.

Plans expire after 15 minutes and apply at most 25 selected actions. New scans and completed apply attempts require a new selection; incomplete scans cannot authorize cleanup. A journal records attempted and actual results. Export the scan for local review; do not attach private machine inventories to public GitHub issues. Codex can run the packaged application's read-only harness with --process-scan --output followed by a chosen report folder. That command does not pause, disable or uninstall anything.


## Review matches and investigate evidence

Open **Settings → Review matches → Review matches…**. The menu can show all
sources, saved Zero Breach indicators, or Defender detections. Opening the review
reads saved reports and current local security status; it does not start a scan
or request remediation. Indicator matches, withdrawn references, investigation
leads, configuration observations, active Defender detections and retained
Defender history keep separate labels. Unavailable evidence is reported in
**Coverage / status**, rather than treated as a clean result.

For a selected row, use **Evidence**, **Copy indicator**, **Open report** or
**Save evidence…**. Where an ordinary local file path is available, **File
location** opens its containing folder, and **Investigate selected** reads its
SHA-256 and Windows Authenticode/company metadata or related process/startup
evidence. Signer status and company metadata are separate facts; neither a hash
nor a signature is a malware verdict. IP indicators can be compared with current
local network endpoints without contacting the address. Shared infrastructure
and current activity do not establish spyware.

**Remedies / Windows Security** requests a fresh security inventory and opens
the existing individual approval review. Defender removal still requires the
complete current active-ID list and resource fingerprint; changed evidence
requires another review. No indicator match authorizes quarantine, deletion or
startup changes. The Windows Security shortcut opens its security page; choose
Protection history there for retained detections.

Reports must be ordinary JSON files within Optimus's Zero Breach report folder,
at most 8 MiB. The review inspects up to 2,000 reported observations, with duplicate
rows collapsed and current Defender evidence retained. Open the original report
for additional observations. Interactive file hashing is bounded to 512 MiB;
changed files/reports and unavailable native inventories are reported explicitly.
Optimus does not send report files or indicators to an online scanner.
