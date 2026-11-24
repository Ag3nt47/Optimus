"""Application services consumed by the Qt interface."""
from __future__ import annotations
import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from .bridge import PowerShellBridge
from .cleaner import Cleaner
from .sampler import ResourceSampler
from .workflow import Preferences, Workflow
from . import performance
from .filesystem import resolve_data_root, default_data_root
from .extended_backend import ExtendedMaintenanceBackend
from .run_review_inventory import service as review_inventory_service, invalidate_on_mutation

class Backend(ExtendedMaintenanceBackend):
    def __init__(self, data_dir: Path | None = None):
        self.data_dir = resolve_data_root(Path(data_dir)) if data_dir is not None else default_data_root()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.bridge = PowerShellBridge(self.data_dir / 'engine')
        self.cleaner = Cleaner(self.data_dir)
        self.sampler = ResourceSampler()
        self.preference_store = Preferences(self.data_dir)
        self.performance_controller = performance.PerformanceController(self.data_dir / 'suspended-processes.json')
        self.workflow = Workflow(self)
        from .browser_privacy import BrowserPrivacy
        self.browser_privacy_engine = BrowserPrivacy(self.data_dir)
        from .browser_cleanup import BrowserSessionController
        self.browser_sessions = BrowserSessionController()
        from .cloud_drive import CloudDrive
        self.cloud = CloudDrive(self.data_dir)
        from .maintenance import Maintenance
        self.maintenance = Maintenance(self.bridge, self.data_dir, restart_reader=self.security_status,
                                       removal_exclusions_reader=self.app_removal_exclusions)
        self.last_audit = None
        from .process_harness import ProcessHarness
        self.process_harness = ProcessHarness(self)
        from .emergency_stop import controller_for
        controller_for(self)

    @staticmethod
    def _list(value):
        return [] if value is None else value if isinstance(value, list) else [value]

    def elevate(self):
        from .elevation import request_administrator
        result = request_administrator()
        if result.get('started') is not True:
            raise RuntimeError('Administrator relaunch was not completed.')
        return dict(result, note='The administrator window is a separate process. Your current window remains open.')

    def source_root(self):
        if os.environ.get('OPTIMUS_ORIGINAL_SOURCE'):
            return Path(os.environ['OPTIMUS_ORIGINAL_SOURCE'])
        return Path(sys.executable).parent / 'source' if getattr(sys, 'frozen', False) else Path(__file__).parents[2]

    def preferences(self):
        return self.preference_store.load()

    def begin_review_inventory(self, *, enabled=True):
        review_inventory_service(self, create=True).begin(enabled=enabled)

    def end_review_inventory(self):
        inventory = review_inventory_service(self)
        if inventory is not None:
            inventory.end()

    def invalidate_review_inventory(self):
        inventory = review_inventory_service(self)
        if inventory is not None:
            inventory.invalidate()

    def review_inventory_status(self):
        inventory = review_inventory_service(self)
        return inventory.status() if inventory is not None else {
            'enabled': False, 'reused_inventories': 0,
            'scope': 'Current workflow read-only application/startup reviews only',
            'maximum_age_seconds': 30}

    def _review_inventory(self, name, fresh_reader):
        inventory = review_inventory_service(self)
        cached = inventory.get(name) if inventory is not None else None
        return fresh_reader() if cached is None else cached

    def installed_apps_review(self):
        """Display metadata only; installed_apps() stays fresh for every action."""
        return self._review_inventory('applications', self.installed_apps)

    def startup_list_review(self):
        """Display metadata only; startup_list() stays fresh for every action."""
        return self._review_inventory('startup', self.startup_list)

    def retention_cleanup(self, kind, settings, *, progress_callback=None, cancel_event=None):
        from .retention_cleanup import RetentionCleanup
        return RetentionCleanup(self.data_dir, scope_reader=self.preferences).run(kind, settings,
            progress_callback=progress_callback, cancel_event=cancel_event)

    def codex_archive_cleanup(self, settings, *, progress_callback=None, cancel_event=None):
        from .codex_archives import run_archive_cleanup
        return run_archive_cleanup(self, settings, progress_callback=progress_callback, cancel_event=cancel_event)

    @staticmethod
    def space_guard_check(settings):
        from .volume_guard import check_drive_buffers
        return check_drive_buffers(settings)

    def save_preferences(self, settings, *, _force_startup_launch=False):
        candidate = self.preference_store.validate(settings)
        from .removal_enforcement import approved
        # Only a reviewed setup/one-click Save can stamp a new removal scope.
        # Startup, toolkit and app-rule saves must not approve new defaults.
        self.last_removal_guard_registration = {}
        with self.preference_store.lock:
            previous = self.preferences()
            receipt = None
            if _force_startup_launch or candidate.get('launch_at_sign_in', False) != previous.get('launch_at_sign_in', False):
                receipt = self._startup_launch_service().set_enabled(candidate['launch_at_sign_in'])
            try:
                saved = self.preference_store.save(candidate)
                if sys.platform == 'win32' and getattr(sys, 'frozen', False):
                    try:
                        registered = self._removal_guard_service().configure(approved(saved), saved)
                        self.last_removal_guard_registration = {'status': 'configured', 'result': registered}
                    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                        # Settings remain saved. A failed task registration is
                        # reported, never counted as background enforcement.
                        from .workflow import atomic_json
                        self.last_removal_guard_registration = {'status': 'needs_review', 'error': str(error)[:2000]}
                    try:
                        from .workflow import atomic_json
                        atomic_json(self.data_dir / 'removal-guard-registration-status.json', self.last_removal_guard_registration)
                    except OSError:
                        pass  # The visible outcome survives even if its status log cannot be written.
                return saved
            except Exception as error:
                if receipt is not None:
                    try:
                        self._startup_launch_service().rollback(receipt)
                    except Exception as rollback_error:
                        raise RuntimeError('Settings were not saved and the sign-in task rollback could not be verified. Check sign-in launch status before retrying.') from rollback_error
                raise error

    def _startup_launch_service(self):
        from .startup_registration import StartupRegistration
        if not hasattr(self, '_startup_registration'):
            self._startup_registration = StartupRegistration(self.data_dir)
        return self._startup_registration

    def _removal_guard_service(self):
        from .removal_enforcement import RemovalGuardRegistration
        return RemovalGuardRegistration(self.data_dir)

    def removal_guard_status(self):
        return self._removal_guard_service().status()

    def enforce_saved_removals(self):
        from .removal_enforcement import run_saved_removals
        return run_saved_removals(self)

    def edge_install_policy(self):
        from .removal_enforcement import approved
        current = self.preferences()
        if not approved(current) or current.get('edge_debloat_enabled') is not True:
            return {'applied': False, 'reason': 'approval_changed', 'supported': False}
        return self.bridge.request('edge_install_policy')

    def startup_launch_status(self):
        return self._startup_launch_service().status()

    def set_startup_launch(self, enabled):
        if type(enabled) is not bool:
            raise ValueError('Sign-in launch must be on or off.')
        settings = self.preferences()
        settings['launch_at_sign_in'] = enabled
        self.save_preferences(settings, _force_startup_launch=True)
        return self.startup_launch_status()

    def optimize(self, settings=None, progress_callback=None, cancel_event=None, *, browser_prompt=None):
        from .emergency_stop import controller_for
        controller = controller_for(self)
        controller.check()
        cancel_event = controller.bind_cancel(cancel_event)
        from .reboot_workflow import run_with_reboot_resume
        return run_with_reboot_resume(self, settings or self.preferences(), progress_callback or (lambda event: None),
                                      cancel_event, browser_prompt=browser_prompt)

    def reconcile_completed_updates(self, *, lease=None):
        from .automatic_update_recovery import reconcile_completed_updates
        return reconcile_completed_updates(self, lease=lease)

    def automatic_update_recovery_probe(self):
        return self.bridge.request('update_recovery_probe', timeout=25)

    def workflow_navigation_status(self):
        navigation = getattr(self.workflow, 'navigation', None)
        return navigation.snapshot() if navigation is not None else {'active': False, 'session_id': None, 'jobs': []}

    def request_workflow_navigation(self, session_id, job_id, revision, action):
        navigation = getattr(self.workflow, 'navigation', None)
        if navigation is None:
            return {'accepted': False, 'message': 'This workflow does not expose active worker navigation.'}
        return navigation.request(session_id, job_id, revision, action)

    def available_fixes(self, report, settings):
        from .post_run_fixes import available_fixes
        return available_fixes(self, report, settings)

    def apply_available_fixes(self, report, settings, *, progress_callback=None, cancel_event=None):
        from .emergency_stop import controller_for
        controller = controller_for(self)
        controller.check()
        cancel_event = controller.bind_cancel(cancel_event)
        from .post_run_fixes import apply_available_fixes
        return apply_available_fixes(self, report, settings, progress_callback=progress_callback, cancel_event=cancel_event)

    def _speed_enhancements_service(self):
        if not hasattr(self, '_speed_service'):
            from .speed_enhancements import SpeedEnhancements
            self._speed_service = SpeedEnhancements(self)
        return self._speed_service

    def speed_enhancements_scan(self):
        return self._speed_enhancements_service().scan()

    def speed_enhancements_history(self):
        return self._speed_enhancements_service().history()

    def _apply_speed_enhancements_stage(self, settings, *, progress_callback=None, cancel_event=None):
        # Workflow already owns the global maintenance lease. Standalone callers
        # enter through apply_speed_enhancements so they cannot overlap a run.
        return self._speed_enhancements_service().apply(settings, progress_callback=progress_callback,
                                                       cancel_event=cancel_event)

    def _speed_maintenance(self, operation):
        from .automation import RunLease
        if not self.workflow.lock.acquire(blocking=False):
            raise RuntimeError('Wait for the current optimization or speed operation to finish.')
        lease = None
        try:
            lease = RunLease(self.data_dir).acquire()
            self.workflow.active = True
            return operation()
        finally:
            try:
                if lease is not None:
                    lease.release()
            finally:
                self.workflow.active = False
                self.workflow.lock.release()

    def apply_speed_enhancements(self, settings=None, *, progress_callback=None, cancel_event=None):
        configuration = self.preference_store.validate(self.preferences() if settings is None else settings)
        return self._speed_maintenance(lambda: self._apply_speed_enhancements_stage(configuration,
            progress_callback=progress_callback, cancel_event=cancel_event))

    def restore_speed_enhancements(self, run_id, *, progress_callback=None, cancel_event=None):
        return self._speed_maintenance(lambda: self._speed_enhancements_service().restore(run_id,
            progress_callback=progress_callback, cancel_event=cancel_event))

    def verify_speed_enhancements(self, report, *, cancel_event=None, timeout=30):
        return self._speed_enhancements_service().verify(report, cancel_event=cancel_event, timeout=timeout)

    def _windows_compatibility_service(self):
        if not hasattr(self, '_windows_compatibility'):
            from .windows_compatibility import WindowsCompatibility
            self._windows_compatibility = WindowsCompatibility(self)
        return self._windows_compatibility

    def _drive_optimization_service(self):
        if not hasattr(self, '_drive_optimizer'):
            from .drive_optimization import DriveOptimization
            self._drive_optimizer = DriveOptimization(self)
        return self._drive_optimizer

    def drive_optimization_scan(self):
        return self._drive_optimization_service().scan()

    def _apply_drive_optimization_stage(self, settings, *, cancel_event=None, progress_callback=None):
        return self._drive_optimization_service().apply(settings, cancel_event=cancel_event,
                                                        progress_callback=progress_callback)

    def optimize_drives(self, settings=None, *, cancel_event=None, progress_callback=None):
        configuration = self.preference_store.validate(self.preferences() if settings is None else settings)
        return self._speed_maintenance(lambda: self._apply_drive_optimization_stage(configuration,
            cancel_event=cancel_event, progress_callback=progress_callback))

    def verify_drive_optimization(self, report, *, cancel_event=None, timeout=30):
        return self._drive_optimization_service().verify(report, cancel_event=cancel_event, timeout=timeout)

    def windows_compatibility_status(self):
        return self._windows_compatibility_service().status()

    def _prepare_windows_compatibility_stage(self, settings, *, cancel_event=None):
        return self._windows_compatibility_service().apply(settings, cancel_event=cancel_event)

    def prepare_windows_compatibility(self):
        return self._speed_maintenance(lambda: self._prepare_windows_compatibility_stage(self.preferences()))

    def verify_windows_compatibility(self, report, *, cancel_event=None, timeout=30):
        return self._windows_compatibility_service().verify(report, cancel_event=cancel_event, timeout=timeout)

    def verify_optimization(self, report, cancel_event=None, timeout=30):
        from .verification import OutcomeVerification
        active = getattr(getattr(self, 'workflow', None), 'last_report', None)
        same_session = active is report or isinstance(active, dict) and active.get('id') == report.get('id')
        return OutcomeVerification(self.data_dir, sampler_status=self.sampler.status if same_session else None,
                                   speed_reader=getattr(self, 'verify_speed_enhancements', None),
                                   compatibility_reader=getattr(self, 'verify_windows_compatibility', None),
                                   drive_reader=getattr(self, 'verify_drive_optimization', None)).verify(
            report, cancel_event=cancel_event, timeout=timeout)

    def _privacy_service(self):
        from .system_privacy import SystemPrivacy
        if not hasattr(self, '_system_privacy_service'):
            from .emergency_stop import controller_for
            self._system_privacy_service = SystemPrivacy(self.data_dir, stop_controller=controller_for(self))
        return self._system_privacy_service

    @invalidate_on_mutation
    def apply_system_privacy(self, settings, cancel_event=None, *, progress_callback=None):
        return self._privacy_service().apply_privacy(settings, cancel_event=cancel_event, progress_callback=progress_callback)

    @invalidate_on_mutation
    def restore_system_privacy(self, change_id, cancel_event=None):
        return self._privacy_service().restore_privacy(change_id, cancel_event=cancel_event)

    def system_privacy_history(self):
        return self._privacy_service().history()

    def scan_spyware(self, cancel_event=None, *, progress_callback=None):
        return self._privacy_service().scan_spyware(cancel_event=cancel_event, progress_callback=progress_callback)

    def scan_spyware_automatic(self, settings, cancel_event=None, *, progress_callback=None):
        configuration = Preferences.validate(settings)
        hours = configuration['defender_scan_reuse_hours'] if configuration['defender_scan_reuse_enabled'] else 0
        return self._privacy_service().scan_spyware(reuse_hours=hours,
            cancel_event=cancel_event, progress_callback=progress_callback)

    def security_status(self):
        return self._privacy_service().security_status()

    @invalidate_on_mutation
    def windows_security_updates(self, settings, cancel_event=None, item_callback=None):
        from .security_updates import SecurityUpdates
        from .emergency_stop import controller_for
        return SecurityUpdates(self.data_dir, stop_controller=controller_for(self)).run(
            settings, cancel_event=cancel_event, item_callback=item_callback)

    def legacy_patch_review(self, context=None):
        from .legacy_support import review_legacy_support
        errors = []
        try:
            applications = getattr(self, 'installed_apps_review', self.installed_apps)()
        except Exception as error:
            applications = []
            errors.append('Installed applications could not be read: ' + type(error).__name__)
        try:
            devices = self.bridge.request('driver_device_inventory', timeout=120)
        except Exception as error:
            devices = {}
            errors.append('Device inventory could not be read: ' + type(error).__name__)
        report = review_legacy_support(context, applications, devices)
        report['errors'] = list(report.get('errors', [])) + errors
        report['failed_items'] = int(report.get('failed_items', 0)) + len(errors)
        self._last_legacy_patch_review = report
        return report

    def apply_security_recommendation(self, recommendation_id, cancel_event=None, *, remediation_consent=None,
                                      allow_saved_update_install=False):
        if recommendation_id == 'review_windows_update' and type(allow_saved_update_install) is not bool:
            raise ValueError('The recommendation must explicitly choose the install or manual review action.')
        if recommendation_id == 'review_windows_update' and allow_saved_update_install is True:
            from .post_run_fixes import _authorized, _settings, apply_saved_windows_security_recommendation
            configuration = _settings(self, self.preferences())
            if _authorized(configuration, 'windows_security_updates'):
                from .emergency_stop import controller_for
                controller = controller_for(self)
                controller.check()
                cancel_event = controller.bind_cancel(cancel_event)
                return self._speed_maintenance(lambda: apply_saved_windows_security_recommendation(
                    self, configuration, cancel_event=cancel_event))
        if recommendation_id == 'review_legacy_patches':
            if cancel_event is not None and cancel_event.is_set():
                return {'cancelled': True, 'review_only': True}
            return getattr(self, '_last_legacy_patch_review', None) or self.legacy_patch_review()
        options = {'remediation_consent': remediation_consent} if remediation_consent is not None else {}
        return self._privacy_service().apply_recommendation(recommendation_id, cancel_event=cancel_event, **options)

    def browser_cleanup_status(self, browser_id):
        return self.browser_sessions.browser_status(browser_id)

    def browser_cleanup_close(self, browser_id, cancel_event=None):
        return self.browser_sessions.close_browser(browser_id, cancel_event=cancel_event)

    def audit(self):
        from . import __version__
        captured_at = time.monotonic()
        snapshot = self.bridge.request('audit')
        if not isinstance(snapshot, dict):
            raise RuntimeError('The Windows audit returned no usable report.')
        self.last_audit = dict(snapshot, EngineVersion=snapshot.get('ToolVersion'),
                               ToolVersion=__version__, ApplicationVersion=__version__)
        inventory = review_inventory_service(self)
        if inventory is not None:
            inventory.seed(self.last_audit, captured_at=captured_at)
        return self.last_audit

    def processes(self):
        return performance.list_performance_candidates()

    def process_harness_scan(self, cancel_event=None):
        return self.process_harness.scan(cancel_event=cancel_event)

    def process_harness_apply(self, request, cancel_event=None):
        return self.process_harness.apply(request, cancel_event=cancel_event)

    def process_harness_export(self, plan_id, destination):
        return self.process_harness.export(plan_id, destination)

    def slowdown_report(self, cancel_event=None):
        from .slowdown import analyze_slowdowns
        return analyze_slowdowns(cancel_event=cancel_event)

    def set_priority(self, record, priority='High'):
        return self.performance_controller.set_process_priority(record, priority)

    def sleep_process(self, record):
        return self.performance_controller.sleep_process(record)

    def wake_process(self, record):
        return self.performance_controller.wake_process(record)

    def wake_all(self):
        return self.performance_controller.wake_all()

    def suspended(self):
        return self.performance_controller.list_suspended()

    def codex_profile(self, priority='High'):
        return self.performance_controller.performance_profile(priority=priority)

    def analysis_start(self, interval=5):
        return self.sampler.start(interval)

    def analysis_stop(self):
        return self.sampler.stop()

    def analysis_status(self):
        return self.sampler.status()

    def set_affinity(self, record, cores):
        return self.performance_controller.set_affinity(record, cores)

    def process_details(self, record):
        local = performance.get_process_details(record)
        local['launch_evidence'] = self.bridge.request('process_details', record=record)
        return local

    def cleanup_categories(self):
        return self.cleaner.categories()

    def cleanup_scan(self, category_ids=None, min_age_days=7, *, progress_callback=None, cancel_event=None):
        if category_ids is None:
            category_ids = ['user-temp']
        return self.cleaner.scan(list(category_ids), int(min_age_days), progress_callback=progress_callback, cancel_event=cancel_event)

    def cleanup_apply(self, plan, *, progress_callback=None, cancel_event=None):
        return self.cleaner.apply(plan, progress_callback=progress_callback, cancel_event=cancel_event)

    def storage_scan(self, root):
        return self.bridge.request('storage_scan', root=str(root), timeout=120)

    def duplicate_scan(self, root):
        return self.bridge.request('duplicate_scan', root=str(root), timeout=120)

    def duplicate_recycle(self, record):
        return self.bridge.request('duplicate_recycle', record=record)

    def duplicate_recycle_approved(self, record):
        approved_record = dict(record, AutomaticApproved=True)
        return self.bridge.request('duplicate_recycle', record=approved_record)

    def startup_list(self):
        return self._list(self.bridge.request('startup_list'))

    @invalidate_on_mutation
    def startup_set(self, record, enabled):
        return self.bridge.request('startup_set', record=record, enabled=bool(enabled))

    @invalidate_on_mutation
    def startup_remove(self, record):
        return self.bridge.request('startup_remove', record=record)

    def services(self):
        return self._list(self.bridge.request('services'))

    @invalidate_on_mutation
    def service_set(self, record, action):
        return self.bridge.request('service_set', record=record, action=action)

    def installed_apps(self):
        return self._list(self.bridge.request('installed_apps'))

    def _saved_app_settings(self):
        from .filesystem import _ordinary_data_path
        from .self_update import _read
        path = self.preference_store.path
        if _ordinary_data_path(path, file=True) is None:
            return self.preferences()
        value = json.loads(_read(path, 4 * 1024 ** 2).decode('utf-8'))
        if not isinstance(value, dict):
            raise ValueError('Saved application protection settings need review.')
        return value

    def app_removal_exclusions(self):
        from .app_removal_protection import EXCLUSIONS_KEY, validate_app_removal_exclusions
        return validate_app_removal_exclusions(self._saved_app_settings().get(EXCLUSIONS_KEY, []))

    def app_protection_inventory(self):
        from .app_removal_protection import removal_app_record
        saved = self.app_removal_exclusions()
        installed = {}
        for raw in self._list(self.bridge.request('installed_apps', friendlyNames=True)):
            row = removal_app_record(raw)
            if row is not None:
                installed.setdefault((row['kind'], row['id'].casefold()), row)
        return {'saved': saved, 'installed': list(installed.values())}

    def save_app_removal_exclusions(self, rows, baseline):
        from .app_removal_protection import EXCLUSIONS_KEY, validate_app_removal_exclusions
        from .automation import RunLease
        from .unattended_configuration import approve_unattended_settings, matches_unattended
        from .workflow import atomic_json
        desired = validate_app_removal_exclusions(rows)
        expected = validate_app_removal_exclusions(baseline)
        with RunLease(self.data_dir), self.preference_store.lock:
            raw = self._saved_app_settings()
            current = self.preference_store.validate(raw)
            if current[EXCLUSIONS_KEY] != expected:
                raise ValueError('Saved app protections changed. Refresh the list before saving.')
            value = dict(raw, **{EXCLUSIONS_KEY: desired})
            candidate = self.preference_store.validate(value)
            # Only a strict narrowing of an already approved scope may retain
            # unattended approval. Unchecking a protection requires review.
            if all(row in desired for row in expected) and matches_unattended(current):
                approved = approve_unattended_settings(candidate)
                value['unattended_scope_hash'] = approved['unattended_scope_hash']
            atomic_json(self.preference_store.path, value)
        return {'saved': desired}

    @invalidate_on_mutation
    def uninstall(self, record):
        from .app_removal_protection import is_removal_protected, removal_app_record
        current = self.installed_apps()
        matched = next((item for item in current if item.get('Identity') == record.get('Identity')
                        and item.get('Name') == record.get('Name')), None)
        if matched is None:
            raise ValueError('The installed-program selection changed. Refresh first.')
        exact = removal_app_record(matched)
        if exact is not None and is_removal_protected(self.app_removal_exclusions(),
                identity=exact['id'], names=(exact['name'],), kind=exact['kind']):
            raise ValueError('This application is protected from removal in Optimus Settings.')
        os.startfile('ms-settings:appsfeatures')
        return {'opened': 'Windows Installed apps', 'search': record.get('Name'), 'note': 'Use the registered Windows uninstall action for this application.'}

    def updates_scan(self):
        self._invalidate_startup_update_result('apps')
        try:
            return self.maintenance.updates_scan()
        finally:
            self._invalidate_startup_update_result('apps')

    def updates_scan_cancellable(self, cancel_event=None):
        self._invalidate_startup_update_result('apps')
        try:
            return self.maintenance.updates_scan(cancel_event=cancel_event)
        finally:
            self._invalidate_startup_update_result('apps')

    def _invalidate_startup_update_result(self, key):
        from .startup_job_reuse import service
        startup_reuse = service(self)
        if startup_reuse is not None:
            startup_reuse.invalidate(key)

    def recheck_held_updates(self, packages, *, cancel_event=None, item_callback=None):
        return self.maintenance.recheck_held_updates(packages, cancel_event=cancel_event, item_callback=item_callback)

    @invalidate_on_mutation
    def update_app(self, package_id):
        return self.maintenance.updates_apply(package_id, confirmed=True)

    @invalidate_on_mutation
    def update_app_unattended(self, package_id, *, cancel_event=None, compatibility_mode=False, progress_callback=None):
        """Saved scope/agreements authorize updates; cancellation still gates installation."""
        from .maintenance import UpdatePreflightError
        before_install = {'installer_started': False, 'outcomeKnown': True, 'running': False}
        try:
            readiness = self.update_disk_readiness()
            if not isinstance(readiness, dict) or type(readiness.get('ready')) is not bool:
                raise ValueError('Invalid installation-space metadata.')
        except Exception as error:
            raise UpdatePreflightError('Installation-space checks failed before any installer started (' + type(error).__name__ + ').') from error
        if readiness['ready'] is not True:
            return {'skipped': True, 'requiresReview': True, 'exitCode': 0,
                    'status': 'deferred', 'note': readiness.get('reason', 'Installation space could not be established.'), 'disk_readiness': readiness, **before_install}
        options = {'cancel_event': cancel_event} if cancel_event is not None else {}
        if progress_callback is not None:
            options['progress_callback'] = progress_callback
        if type(compatibility_mode) is not bool:
            raise UpdatePreflightError('Choose an explicit compatibility mode.')
        if compatibility_mode:
            from .automation import CURRENT_SETUP_VERSION
            try:
                saved = self.preferences()
                if not isinstance(saved, dict):
                    raise ValueError('Invalid saved compatibility metadata.')
            except Exception as error:
                raise UpdatePreflightError('Saved compatibility choices could not be verified before any installer started.') from error
            if saved.get('update_compatibility_mode_enabled') is not True or saved.get('setup_version') != CURRENT_SETUP_VERSION:
                return {'skipped': True, 'requiresReview': True, 'exitCode': None,
                        'status': 'deferred', 'note': 'The saved non-security compatibility choice is off or setup is incomplete.', **before_install}
            try:
                current_security = self.security_status()
            except Exception:
                current_security = {}
            if not isinstance(current_security, dict) or current_security.get('reboot_required') is not False:
                return {'skipped': True, 'requiresReview': True, 'exitCode': None, 'status': 'deferred',
                        'note': 'A Windows restart is pending or its state could not be verified. Compatibility mode did not start an installer.', **before_install}
            options['compatibility_mode'] = True
        from .python_relocation_automation import prepare_python_update
        relocation = prepare_python_update(self, package_id, cancel_event=cancel_event,
            progress_callback=progress_callback)
        if isinstance(relocation, dict) and relocation.get('proceed') is False:
            cancelled = relocation.get('cancelled') is True
            return {'id': package_id, 'package_id': package_id, 'source': 'winget',
                'status': 'cancelled' if cancelled else 'skipped', 'skipped': True,
                'requiresReview': not cancelled, **({'cancelled': True} if cancelled else {}),
                'failure_scope': 'package', 'failureKind': 'python_relocation_repair',
                'exitCode': None, **before_install, 'relocation_repair': relocation,
                'note': relocation.get('reason') or 'The approved Python relocation needs review; other applications can continue.'}
        result = self.maintenance.updates_apply(package_id, confirmed=True, unattended=True, **options)
        if isinstance(result, dict) and isinstance(relocation, dict):
            result = dict(result, relocation_repair=relocation)
        return result

    def app_presence_inspect(self, package_id, source='winget'):
        """Read-only exact catalog and installed identity; grants no apply authority."""
        from .app_presence import WindowsAppPresence
        return WindowsAppPresence(self).inspect(package_id, source)

    def app_presence_capabilities(self):
        from .app_presence import SUPPORTED_INSTALLER_TYPES
        return {'source': 'winget', 'supported': True,
                'installer_types': list(SUPPORTED_INSTALLER_TYPES),
                'note': 'Exact verifiable catalog releases only; quiet install/uninstall runs inside the software worker. Unsupported or ambiguous metadata needs review. This does not block other applications from reinstalling software.'}

    def update_disk_readiness(self):
        """Windows installers need system-drive space even when Optimus is on D:."""
        import shutil
        minimum = 2 * 1024 ** 3
        try:
            drive = os.environ.get('SystemDrive', 'C:') + os.sep
            free = shutil.disk_usage(drive).free
            shortfall = max(0, minimum - free)
            return {'ready': free >= minimum, 'free_bytes': free, 'minimum_free_bytes': minimum,
                    'shortfall_bytes': shortfall, 'system_drive': drive,
                    'reason': (f'{drive.rstrip(os.sep)} updates deferred: {free / 1024 ** 3:.2f} GiB free; '
                               f'free {shortfall:,} more bytes (~{shortfall / 1024 ** 3:.2f} GiB) to reach the 2 GiB installation floor. '
                               'Individual installers can require more.') if shortfall else
                              'System-drive installation-space floor passed; individual installers can require more.'}
        except (OSError, ValueError):
            return {'ready': False, 'reason': 'System-drive free space could not be verified; update installation was deferred.'}

    def drivers_list(self):
        return self._list(self.bridge.request('drivers_list'))

    @staticmethod
    def _driver_discovery_progress(progress_callback, phase, percent=None):
        if progress_callback is not None and not callable(progress_callback):
            raise ValueError('An optional driver discovery callback must be callable.')
        if progress_callback is not None:
            try:
                progress_callback({'phase': phase, 'percent': percent})
            except Exception:
                pass  # A display observer cannot abandon or replay discovery.

    def _driver_updates_scan_raw(self, *, progress_callback=None, cancel_event=None):
        self._invalidate_startup_update_result('drivers')
        self._driver_discovery_progress(progress_callback, 'scan')
        options = ({'progress_callback': progress_callback, 'reportProgress': True}
                   if progress_callback is not None else {})
        if cancel_event is not None:
            options['cancel_event'] = cancel_event
        try:
            scan = self.bridge.request('driver_updates_scan', timeout=300, **options)
        except Exception as error:
            return {'updates': [], 'resultCode': 4, 'source': 'Windows Update', 'error': str(error),
                    'outcomeKnown': False, 'running': True}
        finally:
            self._invalidate_startup_update_result('drivers')
        if not isinstance(scan, dict):
            return {'updates': [], 'resultCode': 4, 'source': 'Windows Update',
                    'error': 'Windows Update returned no usable scan report.'}
        return scan

    def driver_updates_scan(self, *, progress_callback=None, cancel_event=None):
        self._driver_discovery_progress(progress_callback, 'scan')
        options = {'progress_callback': progress_callback} if progress_callback is not None else {}
        scan_options = dict(options)
        if cancel_event is not None:
            scan_options['cancel_event'] = cancel_event
        scan = dict(self._driver_updates_scan_raw(**scan_options))
        if cancel_event is not None and cancel_event.is_set():
            return dict(scan, cancelled=True)
        scan['coverage'] = self.driver_coverage(scan, **options)
        from .driver_coverage import driver_scan_evidence
        evidence = driver_scan_evidence(scan)
        complete = (evidence['complete'] and scan['coverage'].get('inventoryComplete') is True
                    and not scan['coverage'].get('inventoryErrors'))
        self._driver_discovery_progress(progress_callback, 'verify', 100 if complete else None)
        return scan

    def driver_devices(self):
        """Setup inventory only; no online Windows Update scan or changes."""
        return self.driver_coverage({'updates': [], 'resultCode': None,
                                     'source': 'Not scanned (device inventory only)'})


    def driver_coverage(self, scan=None, *, progress_callback=None):
        """Present devices, device problems and exact WUA matches; no changes."""
        from .driver_coverage import build_driver_coverage
        self._driver_discovery_progress(progress_callback, 'device_query')
        options = ({'progress_callback': progress_callback, 'reportProgress': True}
                   if progress_callback is not None else {})
        if scan is None:
            scan = self._driver_updates_scan_raw(**({'progress_callback': progress_callback}
                                                   if progress_callback is not None else {}))
        try:
            inventory = self.bridge.request('driver_device_inventory', timeout=120, **options)
        except Exception as error:
            inventory = {'complete': False, 'devices': [],
                         'errors': [{'source': 'Device inventory', 'error': str(error)}]}
        self._driver_discovery_progress(progress_callback, 'verify')
        return build_driver_coverage(inventory, scan)


    def is_admin(self):
        return bool(ctypes.windll.shell32.IsUserAnAdmin())

    def driver_backup_automatic(self):
        import uuid
        return self.backup_drivers(self.data_dir / 'driver-backups' / uuid.uuid4().hex)

    def driver_backup_for_updates(self, offers, cancel_event=None, item_callback=None):
        """Export and verify only current OEM packages replaced by exact offers."""
        from .driver_update_backup import DriverUpdateBackup
        return DriverUpdateBackup(self).backup(offers, cancel_event=cancel_event, item_callback=item_callback)

    @invalidate_on_mutation
    def driver_update_apply_unattended(self, record, accept_eula=False, *, progress_callback=None, cancel_event=None):
        if accept_eula is not True:
            raise ValueError('Saved driver agreement approval is required.')
        from .automated_system import validate_driver_apply_approval
        from .maintenance import UpdatePreflightError
        try:
            validate_driver_apply_approval(record, self.preferences())
        except Exception as error:
            raise UpdatePreflightError('Current saved driver approval could not be verified; this driver was not started.',
                failure_scope='package', failureKind='driver_approval_changed') from error
        options = {}
        if cancel_event is not None:
            options['cancel_event'] = cancel_event
        if progress_callback is not None:
            if not callable(progress_callback):
                raise ValueError('An optional driver progress callback must be callable.')
            options.update(progress_callback=progress_callback, reportProgress=True)
        options['cleanupDownloads'] = self._driver_payload_cleanup_enabled()
        result = self.bridge.request('driver_update_apply', id=record['id'], revision=record['revision'],
                                     unattended=True, acceptEula=True, record=record, timeout=900, **options)
        if isinstance(result, dict) and isinstance(result.get('download_progress'), dict):
            from .item_progress import normalize_item_progress
            observed = normalize_item_progress(dict(result['download_progress'],
                key='driver:update:' + str(record['id']) + ':' + str(record['revision']),
                label=str(record.get('title') or record['id'])))
            result = dict(result)
            if observed is not None and 'downloaded_bytes' in observed:
                result['download_progress'] = observed
            else:
                result.pop('download_progress', None)
        return result

    @invalidate_on_mutation
    def driver_update_apply(self, record, *, cancel_event=None):
        return self.bridge.request('driver_update_apply', id=record['id'], revision=record['revision'],
                                   cleanupDownloads=self._driver_payload_cleanup_enabled(), timeout=900,
                                   **({'cancel_event': cancel_event} if cancel_event is not None else {}))

    def _driver_payload_cleanup_enabled(self):
        enabled = self.preferences().get('update_payload_cleanup_enabled', True)
        if type(enabled) is not bool:
            raise ValueError('Automatic update-download cleanup must be on or off.')
        return enabled

    def backup_drivers(self, destination):
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        result = subprocess.run([str(Path(os.environ['SystemRoot']) / 'System32/pnputil.exe'), '/export-driver', '*', str(destination)],
                                capture_output=True, text=True, errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=300)
        return {'exit_code': result.returncode, 'output': result.stdout + result.stderr, 'destination': str(destination)}

    def debloat_actions(self):
        return self.maintenance.debloat_actions()

    def debloat_preview(self, action):
        return self.maintenance.debloat_preview(action)

    @invalidate_on_mutation
    def debloat_apply(self, plan, *, progress_callback=None):
        options = {'progress_callback': progress_callback} if progress_callback is not None else {}
        return self.maintenance.debloat_apply(plan, **options)

    def changes(self):
        return (self._list(self.bridge.request('changes')) + self.performance_controller.allocation_history()
                + self._windows_compatibility_service().history())

    @invalidate_on_mutation
    def restore(self, change):
        if change.get('source') == 'python-compatibility':
            return self._speed_maintenance(lambda: self._windows_compatibility_service().restore(change.get('Id') or change.get('id')))
        if change.get('source') == 'python-allocation':
            return self.performance_controller.restore_allocation(change.get('Id') or change.get('id'))
        return self.bridge.request('restore', change=change)

    def registry_scan(self):
        return self.bridge.request('registry_scan')

    @invalidate_on_mutation
    def registry_remove(self, record):
        return self.bridge.request('registry_remove', record=record)

    def registry_restore(self, change):
        return self.bridge.request('registry_restore', change=change)

    def power_plans(self):
        return self._list(self.bridge.request('power_plans'))

    def set_power_plan(self, guid):
        return self.bridge.request('set_power_plan', guid=guid)

    def schedule_list(self):
        return self.maintenance.schedules_list()

    def create_schedule(self, name='Daily audit', time='18:00', mode='audit'):
        if mode != 'audit':
            raise ValueError('Scheduled jobs currently run read-only audits.')
        hour, minute = map(int, time.split(':'))
        return self.maintenance.schedule_create(hour=hour, minute=minute, confirmed=True)

    def remove_schedule(self, name):
        return self.maintenance.schedule_delete(name, confirmed=True)

    def cloud_status(self):
        return self.cloud.status()

    def cloud_configure(self, client_id, tenant='consumers'):
        return self.cloud.configure(client_id, tenant)

    def cloud_connect(self):
        return self.cloud.begin_connect()

    def cloud_poll(self, session_id):
        return self.cloud.poll_connect(session_id)

    def cloud_logout(self):
        return self.cloud.logout()

    def cloud_scan(self, folder_id='root'):
        return self.cloud.scan(folder_id)

    def cloud_approval_scope(self, folder_id='root'):
        return self.cloud.approval_scope(folder_id)

    def cloud_recycle_approved(self, plan, policy, cancel_event=None, item_callback=None):
        return self.cloud.recycle_approved(plan, policy, cancel_event=cancel_event, item_callback=item_callback)

    def cloud_recycle(self, plan):
        return self.cloud.recycle(plan)

    def privacy_profiles(self):
        return self.browser_privacy_engine.profiles()

    def privacy_scan(self, profile_id, categories=None, keep_domains=None, *, browser_prompt=None, cancel_event=None):
        if browser_prompt is not None:
            profile = self.browser_privacy_engine._profile(profile_id)
            identifiers = {'Microsoft Edge': 'edge', 'Google Chrome': 'chrome', 'Brave': 'brave',
                           'Vivaldi': 'vivaldi', 'Mozilla Firefox': 'firefox', 'Opera': 'opera'}
            browser_id = identifiers.get(profile['browser'])
            if not browser_id:
                raise ValueError('This browser is not supported by the close-and-clean prompt.')
            state = self.browser_cleanup_status(browser_id)
            def skip(note):
                return {'skipped': True, 'canApply': False,
                        'profile': {'browser': profile['browser'], 'name': profile['name']},
                        'counts': {}, 'note': note}
            if cancel_event is not None and cancel_event.is_set():
                return skip('Cancelled; this browser was not cleaned.')
            if state.get('complete') is not True or type(state.get('running')) is not bool:
                return skip('Browser process status could not be verified; this browser was skipped.')
            if state['running']:
                question = {'browser_id': browser_id, 'browser': profile['browser'],
                            'processes': [{'pid': item.get('pid'), 'name': item.get('name')} for item in state.get('processes', [])],
                            'categories': list(categories or []), 'profile_count': 1}
                if browser_prompt(question) is not True:
                    return skip('You chose to skip this open browser. It was left running and no data was cleaned.')
                if cancel_event is not None and cancel_event.is_set():
                    return skip('Cancelled before closing the browser; no data was cleaned.')
                result = self.browser_cleanup_close(browser_id, cancel_event=cancel_event)
                if result.get('closed') is not True or result.get('complete') is not True:
                    return skip('The browser did not close completely; it was skipped without forcing it to exit.')
        return self.browser_privacy_engine.scan(profile_id, categories=categories or [], keep_domains=keep_domains or [])

    def privacy_apply(self, plan):
        return self.browser_privacy_engine.apply(plan)

    def privacy_backups(self):
        return self.browser_privacy_engine.list_backups()

    def privacy_restore(self, backup_id, confirmed=False):
        return self.browser_privacy_engine.restore_backup(backup_id, confirmed=confirmed)

    def browser_privacy(self, browser_id='edge'):
        # Browser-native clearing preserves choices about passwords, logins and history.
        browsers = {
            'edge': ([Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')) / 'Microsoft/Edge/Application/msedge.exe', Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Microsoft/Edge/Application/msedge.exe'], 'edge://settings/clearBrowserData'),
            'chrome': ([Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Google/Chrome/Application/chrome.exe', Path(os.environ['LOCALAPPDATA']) / 'Google/Chrome/Application/chrome.exe'], 'chrome://settings/clearBrowserData'),
            'brave': ([Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'BraveSoftware/Brave-Browser/Application/brave.exe'], 'brave://settings/clearBrowserData'),
            'firefox': ([Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Mozilla Firefox/firefox.exe'], 'about:preferences#privacy'),
        }
        if browser_id not in browsers:
            raise ValueError('Unknown browser.')
        candidates, url = browsers[browser_id]
        executable = next((path for path in candidates if path.is_file()), None)
        if not executable:
            raise RuntimeError('This browser was not found in its standard installation locations.')
        subprocess.Popen([str(executable), url])
        return {'opened': str(executable), 'page': url}

    def system_tool(self, tool_id):
        aliases = {'installed-apps': 'apps', 'windows-update': 'updates', 'device-manager': 'devices', 'task-scheduler': 'tasks', 'defrag': 'drives'}
        tool_id = aliases.get(tool_id, tool_id)
        settings = {'storage': 'ms-settings:storagesense', 'updates': 'ms-settings:windowsupdate', 'startup': 'ms-settings:startupapps',
                    'apps': 'ms-settings:appsfeatures', 'recovery': 'ms-settings:recovery', 'privacy': 'ms-settings:privacy-general', 'optional-updates': 'ms-settings:windowsupdate-optionalupdates', 'store-updates': 'ms-windows-store://downloadsandupdates'}
        programs = {'resource-monitor': 'System32/resmon.exe', 'drives': 'System32/dfrgui.exe', 'services': 'System32/services.msc',
                    'tasks': 'System32/taskschd.msc', 'devices': 'System32/devmgmt.msc', 'system-restore': 'System32/rstrui.exe'}
        if tool_id in settings:
            os.startfile(settings[tool_id])
        elif tool_id in programs:
            os.startfile(str(Path(os.environ['SystemRoot']) / programs[tool_id]))
        else:
            raise ValueError('Unknown Windows tool.')
        return {'opened': tool_id}

    def export_report(self, destination):
        snapshot = self.audit()
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        (destination / 'audit.json').write_text(json.dumps(snapshot, indent=2), encoding='utf-8')
        return {'path': str(destination / 'audit.json')}

    def close(self):
        from .emergency_stop import controller_for
        controller_for(self).request_stop()
        self._close_optional_tools()
        self.sampler.stop()
        self.bridge.close()





