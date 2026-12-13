"""Rule-based, fixture-only Optimus UX/workflow review with visual evidence.

No real Backend is constructed. These checks measure layout and exercise a few
explicit UI state transitions; they are not AI criticism, host optimization,
benchmarks or a claim to find every defect. See the report's manual-review gaps.
"""
from __future__ import annotations

import argparse
import copy
import gc
import json
import os
from pathlib import Path
import sys
import threading
import time
import weakref
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / 'src') not in sys.path:
    sys.path.insert(0, str(ROOT / 'src'))

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt
from PySide6.QtGui import QFont, QFontDatabase, QFontMetrics, QKeyEvent, QMovie, QRegion
from PySide6.QtWidgets import (QApplication, QAbstractButton, QMessageBox, QScrollArea,
    QCheckBox, QDialog, QPlainTextEdit, QPushButton, QStyle, QStyleOptionTab, QTabWidget, QToolButton, QWidget, QWizard)

from optimus.automation import CURRENT_SETUP_VERSION
from optimus.filesystem import _ordinary_data_path
from optimus.native_settings import full_native_settings
from optimus.native_ui import NativeOptimusWindow, NativeSetupWizard
from optimus.onboarding import InitialSetupWizard
from optimus.ui import OptimizationProgressWindow, OptimusWindow, SecurityReviewDialog
from optimus.launch_review import ask_launch_review
from optimus.self_update_ui import make_startup_update_dialog, SelfUpdateProgressWindow
from optimus.widgets.recovery_panel import RecoveryPanel
from optimus.widgets.questions import make_yes_no_dialog
from optimus.navigation import NavigationHub
from optimus.workflow import full_optimization_settings
from optimus.widgets.wrapping_checkbox import WrappingCheckBox
from optimus.toolkit_configuration import validate_configuration as validate_toolkit


VIEWPORTS = ((850, 650), (1024, 768))
OPTIONAL_OPERATIONS = ('configure_smart_maintenance', 'activate_smart_maintenance',
    'smart_maintenance_preview', 'smart_maintenance_stop', 'driver_recovery_scan',
    'driver_backup_export', 'driver_backup_verify', 'driver_rollback', 'system_restore_scan',
    'system_restore_create', 'system_restore_delete', 'system_restore_open',
    'file_utilities_capabilities', 'file_utilities_encrypt', 'file_utilities_decrypt',
    'file_utilities_split', 'file_utilities_join', 'file_utilities_shred_plan', 'file_utilities_shred_apply',
    'change_history_scan', 'change_history_revert', 'configure_toolkit', 'toolkit_status',
    'toolkit_check', 'toolkit_preview', 'toolkit_apply', 'toolkit_observe', 'toolkit_resume',
    'toolkit_integrity', 'toolkit_archive_report')
MANUAL_GAPS = [
    {'area': 'CPU and RAM', 'review': 'Run representative workloads and compare measured CPU, memory pressure and responsiveness. Fixture configuration readback cannot establish a speed gain or identify every unnecessary process.'},
    {'area': 'Item progress and live metrics', 'review': 'Fixture phase percentages prove rendering and reset behavior only. Verify real package-manager/installer progress on supported hosts; an unknown percentage must remain unavailable. Computer CPU, passive adapter traffic, reported link speed and cached OS connectivity do not measure Internet capacity or prove maximum performance.'},
    {'area': 'GPU', 'review': 'Check actual GPU utilization, VRAM, temperatures and graphics drivers separately. GPU/shader cache cleanup is not GPU tuning; no overclock or unsupported voltage change is tested.'},
    {'area': 'One-click scope', 'review': 'Confirm that saved approvals match the intended computer. Browser close-or-skip, restarts, vendor installers, process removal and native permissions may still require a decision; maximum automation is not universal unattended support.'},
    {'area': 'Updates and security', 'review': 'Validate real signed catalogs, hardware, reboot state and effective security controls on representative machines. No driver, firmware, Windows upgrade, compatibility workaround or security change is applied by this bot. Validate a future GitHub release update and actual restart/UAC handoff on a disposable managed installation; prompt/progress fixtures do not prove a live self-update.'},
    {'area': 'Files, browsers and cloud', 'review': 'Exercise disposable real profiles, filesystem locks, Trash/Recycle Bin recovery and an explicitly connected test cloud account. No real user file or connected account is touched here.'},
    {'area': 'Accessibility and desktop behavior', 'review': 'Review screenshots, screen readers, high contrast, keyboard order, localization, text scaling, real multi-monitor desktops and animation quality. Offscreen reachability does not prove native desktop usability.'},
    {'area': 'Sandbox and privileged prompts', 'review': 'Review actual source editing/restart handoff, UAC/polkit/macOS authorization, unsaved work and packaging signatures separately. The bot never approves an OS dialog.'},
    {'area': 'Optional recovery and file tools', 'review': 'Constructors, unsupported UI states and cached worker displays use in-memory fixtures. Separate service tests cover disposable files and injected native adapters. This bot does not export drivers, restore Windows, encrypt user documents or prove physical erasure.'},
    {'area': 'Maintenance toolkit', 'review': 'Setup/settings scopes, wrapped controls, preview ownership and explicit fixture approval are exercised. Real cache locks, hardware counters, workload pressure, metered networking, provider agreements and loss of browser undo need separate service/native tests. No real cache, backup, report, package or repair is changed by this review.'},
]


class FixtureBackend:
    """In-memory services only; every mutation is a recorded fixture call."""
    def __init__(self, data_dir, system):
        self.data_dir, self.system = Path(data_dir), system
        self.settings = (full_optimization_settings if system == 'win32' else full_native_settings)()
        self.settings.update(setup_version=CURRENT_SETUP_VERSION, automation_mode='manual',
            reduce_motion=True, background_analysis_enabled=False, speed_enhancements_enabled=True,
            auto_continue_fixes_enabled=False, apply_all_fixes_without_review=False, parallel_app_updates_enabled=False,
            close_other_apps_enabled=False,
            drive_optimization_enabled=False,
            browser_cache_enabled=False, browser_history_enabled=False, browser_cookies_enabled=False,
            browser_download_history_enabled=False, post_process_review_enabled=True)
        self.saved = []
        self.optimize = Mock(side_effect=AssertionError('Only an explicitly installed fixture workflow may run.'))
        self.available_fixes = Mock(return_value={
            'actions': [{'id': 'fixture-correction', 'title': 'Apply the eligible fixture correction', 'kind': 'fixture'}],
            'manual_items': [{'id': 'fixture-restart', 'title': 'Review a restart', 'reason': 'Manual action remains required.'}],
            'summary': 'One fixture action and one manual item.'})
        self.apply_available_fixes = Mock()
        self.speed_enhancements_scan = Mock(return_value=speed_report())
        self.apply_speed_enhancements = Mock()
        self.speed_enhancements_history = Mock(return_value=[])
        self.restore_speed_enhancements = Mock()
        self.analysis_start, self.analysis_stop = Mock(), Mock()
        for name in OPTIONAL_OPERATIONS:
            setattr(self, name, Mock(side_effect=AssertionError('Only explicitly requested fixture operations may run.')))
        self.smart_maintenance_status = Mock(return_value={'status': 'stopped', 'running': False,
            'note': 'Fixture monitoring remains stopped until launch approval.'})
        self.worker_status = Mock(return_value=[])
        self.navigation = NavigationHub()
        self.navigation_requests = []

    def workflow_navigation_status(self):
        return self.navigation.snapshot()

    def request_workflow_navigation(self, session, job, revision, action):
        self.navigation_requests.append((session, job, revision, action))
        return self.navigation.request(session, job, revision, action)

    def preferences(self):
        return copy.deepcopy(self.settings)

    def save_preferences(self, settings):
        self.saved.append(copy.deepcopy(settings))
        self.settings = copy.deepcopy(settings)
        return self.preferences()

    def cleanup_categories(self):
        return [{'id': 'fixture-temp', 'name': 'Disposable fixture temporary files',
                 'available': True, 'process_names': []}]


def speed_report(status='deferred'):
    return {'id': 'b' * 32, 'status': status, 'restore_available': False,
        'counts': {'applied': 0, 'deferred': 1}, 'failed_items': 0,
        'summary': '0 applied; 1 deferred. Permission or hardware support requires review.',
        'items': [{'id': 'fixture-power', 'title': 'Fixture power policy', 'status': 'deferred',
                   'reason': 'The supported control is unavailable in this fixture.'}]}


def workflow_report(identity='a' * 32, **changes):
    report = {'id': identity, 'status': 'completed', 'cancelled': False, 'stages': [],
        'security_review': {'recommendations': [{'id': 'fixture-manual', 'title': 'Review the remaining fixture finding'}]},
        'process_review': {'complete': True, 'actions': []},
        'final_verification': {'status': 'unverified', 'counts': {'confirmed': 0, 'unverified': 1},
            'coverage_complete': False}, 'summary': 'Fixture stages returned; one outcome remains unverified.'}
    report.update(changes)
    return report


def drain(app, predicate=lambda: True, *, timeout=5):
    deadline = time.monotonic() + timeout
    while True:
        app.processEvents()
        if predicate():
            return
        if time.monotonic() >= deadline:
            raise RuntimeError('The bounded fixture UI transition did not finish.')
        time.sleep(.005)


def _rect(rect):
    return {'x': rect.x(), 'y': rect.y(), 'width': rect.width(), 'height': rect.height()}


CORE_WORKERS = ('maintenance', 'software_updates', 'driver_updates', 'security_scan')


def window_rect(control, window):
    """Compare widgets in one coordinate system, even across layout parents."""
    return control.rect().translated(control.mapTo(window, QPoint()))


def control_geometry(control, window, *, hit_test=False):
    """Require the real painted control to fit every clipping ancestor."""
    rectangle = window_rect(control, window)
    visible = control.visibleRegion().boundingRect()
    ancestor, clipped = control.parentWidget(), []
    while ancestor is not None:
        if not ancestor.rect().adjusted(-1, -1, 1, 1).contains(window_rect(control, ancestor)):
            clipped.append(ancestor.objectName() or ancestor.metaObject().className())
        if ancestor is window:
            break
        ancestor = ancestor.parentWidget()
    hit = window.childAt(control.mapTo(window, control.rect().center()))
    hit_ok = hit is control or hit is not None and control.isAncestorOf(hit)
    passed = (control.isVisibleTo(window) and control.isVisible()
        and control.width() > 0 and control.height() > 0 and not clipped
        and visible.width() >= control.width() - 2 and visible.height() >= control.height() - 2
        and window.rect().contains(rectangle) and (not hit_test or hit_ok))
    return {'reachable': passed, 'geometry': _rect(rectangle), 'visible_region': _rect(visible),
            'clipped_ancestors': clipped, 'hit': hit_ok}


def worker_reason_fits(card, progress, app=None):
    """A brief may hide on small views or use spare room without obscuring controls."""
    label = card.details
    if label.isHidden():
        return True
    app = app or QApplication.instance()
    previous = progress.body_scroll.verticalScrollBar().value()
    try:
        reveal_control(label, progress, app)
        rectangle = window_rect(label, card)
        controls = (card.heading, card.status, card.progress, card.totals, card.activity_ring,
                    *card.navigation_buttons.values())
        lines = label.visible_text.splitlines()
        return (0 < len(lines) <= 2 and label._max_lines <= 2
            and label.height() >= label.fontMetrics().lineSpacing() * len(lines)
            and all(label.fontMetrics().horizontalAdvance(line) <= label.contentsRect().width() for line in lines)
            and card.contentsRect().contains(rectangle)
            and not any(rectangle.intersects(window_rect(control, card)) for control in controls)
            and control_geometry(label, progress, hit_test=True)['reachable']
            and label.toolTip() == label.text() and label.accessibleDescription() == label.text())
    finally:
        progress.body_scroll.verticalScrollBar().setValue(previous)
        app.processEvents()


def installer_warning_caption_fits(card, progress, app=None):
    """Require the concise warning and only the elision measured room needs."""
    label = card.details
    expected = 'Previous installer needs review.\nNo automatic retry started.'
    if label._summary != expected:
        return False
    if label.isHidden():
        return True
    if not worker_reason_fits(card, progress, app):
        return False
    metrics, width = label.fontMetrics(), label.contentsRect().width()
    if label._max_lines == 1:
        return label.visible_text == metrics.elidedText(' '.join(expected.split()), Qt.ElideRight, width)
    if all(metrics.horizontalAdvance(line) <= width for line in expected.splitlines()):
        return label.visible_text == expected
    painted, complete = ' '.join(label.visible_text.split()), ' '.join(expected.split())
    return (painted.endswith('…') and complete.startswith(painted[:-1]) or painted == complete)


def measure_dashboard(progress, app=None):
    """Measure fixed geometry and separately reveal each core control if needed."""
    app = app or QApplication.instance()
    cards = [progress.worker_cards[identity] for identity in CORE_WORKERS]
    body = progress.body_scroll
    initial_scroll = body.verticalScrollBar().value()
    rectangles = [window_rect(card, body.widget()) for card in cards]
    initially_visible = all(control_geometry(card, progress)['reachable'] for card in cards)
    essentials, hits, labels, body_parents, internal_overlap = [], [], [], [], []
    for card in cards:
        body_parents.append(body.widget().isAncestorOf(card) and not progress.content_scroll.isAncestorOf(card))
        controls = [card.heading, card.status, card.progress, card.totals, card.activity_ring,
                    *card.navigation_buttons.values()]
        for control in controls:
            reveal_control(control, progress, app)
            result = control_geometry(control, progress, hit_test=isinstance(control, QAbstractButton))
            essentials.append(result['reachable'] and card.contentsRect().contains(window_rect(control, card)))
            if isinstance(control, QAbstractButton):
                hits.append(result['reachable'] and result['hit'])
        field_rectangles = [window_rect(control, card) for control in controls]
        internal_overlap.append(any(rect.intersects(other) for index, rect in enumerate(field_rectangles)
                                    for other in field_rectangles[index + 1:]))
        labels.append(all(label.toolTip().strip() and label.accessibleDescription().strip()
            and all(label.fontMetrics().horizontalAdvance(line) <= label.contentsRect().width()
                    for line in label.visible_text.splitlines())
            for label in (card.heading, card.status, card.totals)))
    body.verticalScrollBar().setValue(initial_scroll)
    app.processEvents()
    return {'all_visible': initially_visible, 'body_scroll': all(body_parents),
        'all_reachable': all(essentials) and all(hits),
        'essentials': all(essentials), 'labels': all(labels),
        'navigation_hitboxes': all(hits),
        'no_internal_overlap': not any(internal_overlap),
        'equal_cards': max(rect.width() for rect in rectangles) - min(rect.width() for rect in rectangles) <= 1
            and max(rect.height() for rect in rectangles) - min(rect.height() for rect in rectangles) <= 1,
        'no_overlap': all(not rect.intersects(other) for index, rect in enumerate(rectangles)
                          for other in rectangles[index + 1:]),
        'two_by_two': progress.worker_grid._columns == 2
            and [progress.worker_grid.grid.getItemPosition(index)[:2] for index in range(4)]
                == [(0, 0), (0, 1), (1, 0), (1, 1)],
        'footer_clear': window_rect(body, progress).bottom()
            < window_rect(progress.details_toggle, progress).top()
            and all(control_geometry(control, progress, hit_test=True)['reachable']
                    for control in (progress.cancel_button, progress.details_toggle, progress.fullscreen.button)),
        'no_horizontal_scroll': body.horizontalScrollBar().maximum() == 0,
        'cards': [_rect(rect) for rect in rectangles]}


def reveal_control(control, window, app):
    """Select containing tabs, then test actual scroll reachability inside out."""
    parents, parent = [], control.parentWidget()
    while parent is not None:
        parents.append(parent)
        if parent is window:
            break
        parent = parent.parentWidget()
    for parent in reversed(parents):
        if isinstance(parent, QTabWidget):
            for index in range(parent.count()):
                page = parent.widget(index)
                if page is control or page.isAncestorOf(control):
                    parent.setCurrentIndex(index)
                    break
    app.processEvents()
    scrolls = []
    # Newly selected nested pages can complete a height-for-width layout while
    # ensureWidgetVisible processes its first request. Repeat the real scroll
    # once against the settled geometry; never count clipped pixels as visible.
    for attempt in range(2):
        scrolls = []
        for parent in parents:
            if isinstance(parent, QScrollArea) and parent.widget() is not None and parent.widget().isAncestorOf(control):
                parent.ensureWidgetVisible(control, 4, 4)
                app.processEvents()
                # QSpinBox can expose its smaller editor focus rectangle to
                # ensureWidgetVisible. Scroll against the complete outer
                # control too, using the same real scrollbar a user can move.
                position = control.mapTo(parent.viewport(), QPoint(0, 0))
                vertical, horizontal = parent.verticalScrollBar(), parent.horizontalScrollBar()
                if position.y() < 0:
                    vertical.setValue(vertical.value() + position.y() - 4)
                elif position.y() + control.height() > parent.viewport().height():
                    vertical.setValue(vertical.value() + position.y() + control.height() - parent.viewport().height() + 4)
                if position.x() < 0:
                    horizontal.setValue(horizontal.value() + position.x() - 4)
                elif position.x() + control.width() > parent.viewport().width():
                    horizontal.setValue(horizontal.value() + position.x() + control.width() - parent.viewport().width() + 4)
                app.processEvents()
                scrolls.append({'vertical': parent.verticalScrollBar().value(),
                    'vertical_max': parent.verticalScrollBar().maximum(),
                    'horizontal': parent.horizontalScrollBar().value(),
                    'horizontal_max': parent.horizontalScrollBar().maximum()})
    return scrolls


def measure_button(control, window, viewport, app):
    """A scrolled control passes only when its whole button can be reached."""
    scrolls = reveal_control(control, window, app)
    text = control.text().replace('&', '').strip()
    accessible_name = control.accessibleName().strip()
    # A generic hover description must not turn a blank visible action into a
    # labelled one. Icon-only actions require an explicit meaningful name;
    # tooltips describe their action but cannot establish its identity.
    icon_only_named = (not control.icon().isNull() and bool(accessible_name)
        and accessible_name.casefold() not in ('button', 'control', 'activate this control.',
            control.metaObject().className().casefold()))
    name = text or (accessible_name if icon_only_named else '')
    top_left = control.mapTo(window, QPoint(0, 0))
    geometry = control.rect().translated(top_left)
    visible = control.visibleRegion().boundingRect()
    minimum_text_width = control.fontMetrics().horizontalAdvance(text) + (12 if text else 0)
    if not control.icon().isNull():
        minimum_text_width += control.iconSize().width() + 4
    visible_to_window = control.isVisibleTo(window) and control.isVisible()
    actual = control_geometry(control, window, hit_test=True)
    reachable = (actual['reachable'] and geometry.right() < viewport[0] and geometry.bottom() < viewport[1])
    wrapped = isinstance(control, WrappingCheckBox)
    legible = bool(name) and (control.height() + 2 >= control.heightForWidth(control.width())
                             if wrapped else not text or minimum_text_width <= control.width() + 2)
    return {'label': name, 'status': 'passed' if reachable and legible else 'failed',
        'reason': 'Label and full button are reachable after any required scrolling.' if reachable and legible
            else 'The required action is hidden, clipped, outside the requested viewport or has an unreadable/blank label.',
        'geometry': _rect(geometry), 'visible_region': _rect(visible),
        'visible_text': text, 'named_icon_only': not bool(text) and icon_only_named,
        'minimum_text_width': minimum_text_width, 'wrapped_label': wrapped, 'enabled': control.isEnabled(),
        'visible': visible_to_window, 'scrolls': scrolls, 'ancestor_geometry': actual}


def measure_tab_label(bar, index):
    """Measure actual styled text, excluding native tab border decoration."""
    label = bar.tabText(index)
    option = QStyleOptionTab()
    bar.initStyleOption(option, index)
    style = bar.style()
    text_area = style.subElementRect(QStyle.SE_TabBarTabText, option, bar)
    painted = style.itemTextRect(option.fontMetrics, text_area,
        Qt.AlignCenter | Qt.TextShowMnemonic, bool(option.state & QStyle.State_Enabled), option.text)
    available = QRegion(bar.visibleRegion())
    for button in bar.findChildren(QToolButton):
        if button.isVisibleTo(bar):
            available -= QRegion(button.rect().translated(button.mapTo(bar, QPoint(0, 0))))
    full_label = option.text.replace('&', '') == label.replace('&', '')
    passed = (bool(label.strip()) and full_label and not painted.isEmpty()
              and QRegion(painted).subtracted(available).isEmpty()
              and bar.tabAt(painted.center()) == index)
    return {'status': 'passed' if passed else 'failed', 'label': label,
            'painted_text': option.text, 'tab_geometry': _rect(option.rect),
            'text_area': _rect(text_area), 'painted_text_geometry': _rect(painted),
            'visible_region': _rect(available.boundingRect()),
            'reason': 'The complete painted label and its tab hit area are reachable; native decorative border overhang is excluded.'
                      if passed else 'The styled tab text is elided, clipped, hidden by a scroll arrow or outside its own reachable tab hit area.'}


def documentation_comparison(root=ROOT):
    """Inventory existing claims for human comparison; do not certify prose."""
    result = []
    for relative in ('docs/FEATURES.md', 'docs/PLATFORMS.md'):
        path = root / relative
        if not path.is_file():
            result.append({'source': relative, 'status': 'missing', 'sections': [], 'capabilities': []})
            continue
        lines = path.read_text(encoding='utf-8').splitlines()
        headings = [line.lstrip('#').strip() for line in lines if line.startswith('#')]
        capabilities = [line.split('|')[1].strip() for line in lines
                        if line.startswith('|') and len(line.split('|')) >= 4
                        and line.split('|')[1].strip() not in ('---', 'Capability', 'Feature')]
        result.append({'source': relative, 'status': 'manual_comparison_required',
            'sections': headings, 'capabilities': capabilities,
            'reason': 'Documentation inventory only. Compare native limits with the exercised fixture paths and manual-review gaps; prose matching is not proof of support.'})
    return result


def measure_fullscreen_routing(app, *, window_counts=(1, 16, 64), events=100):
    """Count actual Qt callbacks on inert hidden windows, never wall-clock speed."""
    from optimus.widgets.fullscreen import FullScreenControl
    class CountingControl(FullScreenControl):
        def __init__(self, window):
            self.callback_types = []
            super().__init__(window)
        def eventFilter(self, watched, event):
            self.callback_types.append(event.type())
            return super().eventFilter(watched, event)
    samples = []
    unrelated = QWidget()
    unrelated.setAttribute(Qt.WA_DontShowOnScreen, True)
    try:
        for count in window_counts:
            windows, controls = [], []
            try:
                for _ in range(count):
                    window = QWidget()
                    window.setAttribute(Qt.WA_DontShowOnScreen, True)
                    windows.append(window)
                    controls.append(CountingControl(window))
                del window
                drain(app)
                for control in controls:
                    control.callback_types.clear()
                del control
                for _ in range(events):
                    app.sendEvent(unrelated, QEvent(QEvent.User))
                unrelated_calls = [len(control.callback_types) for control in controls]
                for control in controls:
                    control.callback_types.clear()
                del control
                app.sendEvent(windows[0], QKeyEvent(QEvent.ShortcutOverride, Qt.Key_A, Qt.NoModifier))
                ordinary_key_calls = [len(control.callback_types) for control in controls]
                for control in controls:
                    control.callback_types.clear()
                del control
                # ShortcutOverride reaches the target handler without changing
                # a window state or starting any workflow.
                app.sendEvent(windows[0], QKeyEvent(QEvent.ShortcutOverride, Qt.Key_F11, Qt.NoModifier))
                routed_key_calls = [len(control.callback_types) for control in controls]
                router = getattr(app, '_optimus_fullscreen_router', None)
                one_router = (router is not None and router.parent() is app
                    and app.findChildren(QObject, 'OptimusFullScreenRouter') == [router])
                refs = [(weakref.ref(window), weakref.ref(control)) for window, control in zip(windows, controls)]
                samples.append({'hidden_windows': count, 'unrelated_events': events,
                    'unrelated_callbacks': unrelated_calls, 'ordinary_key_callbacks': ordinary_key_calls,
                    'routed_key_callbacks': routed_key_calls, 'one_application_router': one_router})
            finally:
                for window in windows:
                    window.deleteLater()
                if windows:
                    del window
                windows.clear()
                controls.clear()
                app.sendPostedEvents(None, QEvent.DeferredDelete)
                drain(app)
                gc.collect()
            samples[-1]['retained_wrappers_after_destruction_and_gc'] = sum(
                reference() is not None for pair in refs for reference in pair)
        return {'samples': samples, 'fixture_windows_only': True, 'timing_thresholds_used': False}
    finally:
        unrelated.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        drain(app)


class CriticalReview:
    def __init__(self, output, *, system=None):
        self.output = Path(output).absolute()
        _ordinary_data_path(self.output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.output = self.output.resolve()
        self.system = system or sys.platform
        self.app = QApplication.instance() or QApplication([])
        self._previous_quit, self._previous_font = self.app.quitOnLastWindowClosed(), self.app.font()
        self._font_ids = []
        self.app.setQuitOnLastWindowClosed(False)
        # Qt's Windows offscreen plugin can expose no system font database.
        # Register installed fonts in this process, without downloading or
        # installing anything. Missing glyphs are review-environment failures.
        loaded_fonts = []
        if sys.platform == 'win32' and self.app.platformName() == 'offscreen':
            fonts = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'
            for name in ('segoeui.ttf', 'segoeuib.ttf', 'seguisb.ttf', 'arial.ttf'):
                candidate = fonts / name
                if candidate.is_file():
                    identity = QFontDatabase.addApplicationFont(str(candidate))
                    if identity >= 0:
                        self._font_ids.append(identity)
                        loaded_fonts.append(name)
            self.app.setFont(QFont('Segoe UI', 10))
        elif not QFontMetrics(self.app.font()).inFont('A'):
            candidates = (('/System/Library/Fonts/Helvetica.ttc',
                           '/System/Library/Fonts/SFNS.ttf',
                           '/System/Library/Fonts/Supplemental/Arial.ttf') if sys.platform == 'darwin' else
                          ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                           '/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf'))
            for value in candidates:
                candidate = Path(value)
                if not candidate.is_file():
                    continue
                identity = QFontDatabase.addApplicationFont(str(candidate))
                families = QFontDatabase.applicationFontFamilies(identity) if identity >= 0 else []
                if families:
                    self._font_ids.append(identity)
                    loaded_fonts.append(candidate.name)
                    self.app.setFont(QFont(families[0], 10))
                    if QFontMetrics(self.app.font()).inFont('A'):
                        break
        self.report = {'schema': 1, 'review_kind': 'deterministic fixture UX/workflow checks',
            'platform': self.system, 'runtime_platform': sys.platform, 'qt_platform': self.app.platformName(),
            'review_fonts_registered': loaded_fonts,
            'viewports': [list(value) for value in VIEWPORTS], 'host_maintenance_applied': False,
            'coverage_complete': False, 'checks': [], 'screenshots': [],
            'manual_review': copy.deepcopy(MANUAL_GAPS),
            'skipped_checks': [{'area': item['area'], 'status': 'not_exercised', 'reason': item['review']}
                               for item in MANUAL_GAPS],
            'documentation_comparison': documentation_comparison(),
            'limitations': 'Rule-based geometry and selected fixture transitions only. This is not AI review, a performance benchmark, exhaustive bug detection or verification of real operating-system changes.'}
        metrics = QFontMetrics(self.app.font())
        self.check('review-environment.font-glyphs', all(metrics.inFont(character) for character in 'Optimus Yes No'),
            'The review renderer must have real glyphs before text geometry is meaningful.')
        # An offscreen plugin commonly exposes an artificial 800x800 screen.
        # Exercise the real fitter against an explicit virtual desktop so the
        # requested client viewports stay exact; small-screen fitting has its
        # own independent regression fixtures. No production bypass is added.
        self._geometry_override = patch('optimus.widgets.window_geometry.available_screen_geometry',
                                        return_value=QRect(0, 0, 1920, 1080))
        self._geometry_override.start()
        self.report['fixture_available_screen'] = [0, 0, 1920, 1080]

    def close(self):
        if self._geometry_override is not None:
            self._geometry_override.stop()
            self._geometry_override = None
        self.app.setQuitOnLastWindowClosed(self._previous_quit)
        self.app.setFont(self._previous_font)
        for identity in self._font_ids:
            QFontDatabase.removeApplicationFont(identity)
        self._font_ids.clear()

    def check(self, identity, passed, reason, *, evidence=None, severity='critical'):
        item = {'id': identity, 'status': 'passed' if passed else 'failed',
                'severity': severity, 'reason': reason}
        if evidence is not None:
            item['evidence'] = evidence
        self.report['checks'].append(item)
        return passed

    def viewport(self, widget, dimensions, identity):
        widget.setAttribute(Qt.WA_DontShowOnScreen, True)
        widget.resize(*dimensions)
        widget.show()
        drain(self.app)
        # Initial owner-relative fitting remains active. Then exercise a real
        # user resize to this particular fixture viewport before measuring it.
        widget.resize(*dimensions)
        drain(self.app)
        actual = [widget.width(), widget.height()]
        contained = actual[0] <= dimensions[0] and actual[1] <= dimensions[1]
        exact = actual == list(dimensions)
        self.check(identity + '.viewport', contained if isinstance(widget, QMessageBox) else exact,
            'The requested client viewport must contain the complete window; an oversized minimum is a usability failure.',
            evidence={'requested': list(dimensions), 'actual': actual,
                      'minimum': [widget.minimumWidth(), widget.minimumHeight()],
                      'device_pixel_ratio': widget.devicePixelRatioF()})

    def buttons(self, widget, dimensions, identity, controls):
        for index, control in enumerate(controls):
            measured = measure_button(control, widget, dimensions, self.app)
            self.check(identity + f'.button-{index}', measured['status'] == 'passed',
                       measured['reason'], evidence=measured)

    def screenshot(self, widget, name):
        path = self.output / (name + '.png')
        _ordinary_data_path(path, file=True)
        if not widget.grab().save(str(path)):
            raise RuntimeError('A review screenshot could not be saved.')
        self.report['screenshots'].append({'name': name, 'file': path.name,
            'logical_size': [widget.width(), widget.height()],
            'device_pixel_ratio': widget.devicePixelRatioF()})

    def dispose(self, window):
        settings = getattr(window, '_settings_window', None)
        if settings is not None:
            settings.speed_enhancements_panel.shutdown()
            settings.pool.waitForDone(5000)
            drain(self.app)
            settings.busy = False
            settings.close()
            settings.deleteLater()
        window._cancel.set()
        window.pool.waitForDone(5000)
        drain(self.app)
        window._pending_post_review = window._pending_auto_fixes = None
        window._post_review_active = False
        window._quitting = True
        if window._progress_window is not None:
            window._progress_window.completed = True
            window._progress_window.close()
        window.shutdown()
        window.close()
        window.deleteLater()
        drain(self.app)

    def review_setup(self, backend, dimensions, prefix):
        factory = InitialSetupWizard if self.system == 'win32' else NativeSetupWizard
        wizard = factory(backend, preferences=backend.preferences(), first_run=False)
        try:
            self.viewport(wizard, dimensions, prefix + '.setup')
            original = backend.preferences()
            pages = []
            for index, page_id in enumerate(wizard.pageIds()):
                # QWizard owns navigation and page initialization; next() uses
                # real validation without ever accepting/saving the last page.
                if index:
                    wizard.next()
                    drain(self.app)
                current = wizard.currentId()
                self.check(prefix + f'.setup.page-{index}', current == page_id,
                    'Setup pages must be reachable through normal Next navigation.',
                    evidence={'expected': page_id, 'observed': current})
                if current != page_id:
                    break
                pages.append(current)
                controls = [wizard.button(which) for which in (QWizard.BackButton, QWizard.NextButton,
                    QWizard.FinishButton, QWizard.CancelButton) if wizard.button(which).isVisible()]
                self.buttons(wizard, dimensions, prefix + f'.setup.page-{index}', controls)
                # Explicit inventory buttons inside scroll content must be
                # reachable, but are never clicked against a real backend.
                body_buttons = [button for button in wizard.currentPage().findChildren(QAbstractButton)
                                if button.isVisibleTo(wizard) and button.inherits('QPushButton')]
                self.buttons(wizard, dimensions, prefix + f'.setup.content-{index}', body_buttons)
                editor = getattr(wizard, 'toolkit_choices', None)
                if editor is not None and wizard.currentPage().isAncestorOf(editor):
                    self.review_toolkit_choices(editor, wizard, dimensions, prefix + '.setup-toolkit',
                                                screenshot_prefix=prefix + '-setup-toolkit', screenshot_tabs=(1, 3))
                if index in (0, len(wizard.pageIds()) - 1):
                    self.screenshot(wizard, prefix + f'-setup-{index}')
            self.check(prefix + '.setup.no-implicit-save', not backend.saved and backend.preferences() == original,
                'Navigating setup must not save or run maintenance before Save choices.')
        finally:
            wizard.reject()
            wizard.deleteLater()
            drain(self.app)

    def review_navigation(self, settings, dimensions, prefix):
        for name, page in settings.pages.items():
            settings.select_page(name, load=False)
            drain(self.app)
            selected = (settings.tabs.currentIndex() == page if isinstance(page, int)
                        else settings.stack.currentWidget() is page)
            self.check(prefix + '.navigation.' + name, selected,
                'The settings navigation route must reach its corresponding page without invoking a backend operation.')
        settings.select_page('Settings', load=False)
        if hasattr(settings, 'navigation'):
            self.buttons(settings, dimensions, prefix + '.navigation', list(settings.navigation.values()))

    def review_toolkit_choices(self, editor, window, dimensions, identity, *, screenshot_prefix, screenshot_tabs=()):
        """Inspect all scoped controls, without saving or enabling maintenance."""
        initial, selected = editor.choices(), editor.tabs.currentIndex()
        self.check(identity + '.six-scopes', editor.tabs.count() == 6,
            'Setup and Settings must expose workload, app caches, folder growth, recovery, measurements and update scopes.')
        for index in range(editor.tabs.count()):
            editor.tabs.setCurrentIndex(index)
            drain(self.app)
            page = editor.tabs.widget(index)
            measured = measure_tab_label(editor.tabs.tabBar(), index)
            self.check(identity + f'.tab-{index}.label', measured['status'] == 'passed',
                       measured['reason'], evidence=measured)
            controls = page.findChildren(QAbstractButton)
            self.buttons(window, dimensions, identity + f'.tab-{index}', controls)
            for number, control in enumerate(editor.fields.values()):
                if not page.isAncestorOf(control) or isinstance(control, QAbstractButton):
                    continue
                scrolls = reveal_control(control, window, self.app)
                visible = control.visibleRegion().boundingRect()
                rectangle = control.rect().translated(control.mapTo(window, QPoint(0, 0)))
                self.check(identity + f'.tab-{index}.field-{number}', control.isVisibleTo(window)
                    and control.width() > 0 and control.height() > 0
                    and visible.width() >= control.width() - 2 and visible.height() >= control.height() - 2
                    and rectangle.left() >= 0 and rectangle.top() >= 0
                    and rectangle.right() < dimensions[0] and rectangle.bottom() < dimensions[1],
                    'A scope age, count, size or path input must be completely reachable after real tab and scroll navigation.',
                    evidence={'geometry': _rect(rectangle), 'visible_region': _rect(visible), 'scrolls': scrolls,
                              'field': next((list(key) for key, field in editor.fields.items() if field is control), [])})
            for number, control in enumerate(page.findChildren(QPlainTextEdit)):
                reveal_control(control, window, self.app)
                self.check(identity + f'.tab-{index}.text-{number}', control.width() > 60
                    and control.height() >= 70 and control.isVisibleTo(window),
                    'Multi-selection input must remain reachable and tall enough to edit separate approved IDs or paths.')
            if index in screenshot_tabs:
                if isinstance(page, QScrollArea):
                    page.verticalScrollBar().setValue(0)
                    drain(self.app)
                self.screenshot(window, screenshot_prefix + '-' + str(index))
        editor.tabs.setCurrentIndex(1)
        buttons = {button.text(): button for button in editor.tabs.widget(1).findChildren(QPushButton)}
        original_apps = {key: control.isChecked() for key, control in editor.cache_apps.items()}
        enabled = editor.fields[('application_caches', 'enabled')].isChecked()
        select, clear = buttons.get('Select all apps'), buttons.get('Clear all apps')
        if select is not None and clear is not None:
            select.click()
            all_selected = all(control.isChecked() for control in editor.cache_apps.values())
            clear.click()
            all_cleared = not any(control.isChecked() for control in editor.cache_apps.values())
            for key, checked in original_apps.items():
                editor.cache_apps[key].setChecked(checked)
        else:
            all_selected = all_cleared = False
        self.check(identity + '.selection-controls', all_selected and all_cleared
            and editor.fields[('application_caches', 'enabled')].isChecked() == enabled,
            'Select all/Clear all must change app selections without silently enabling cache deletion.')
        self.check(identity + '.no-implicit-scope-change', editor.choices() == initial,
            'Reviewing tabs and restoring fixture selections must preserve the initial complete scope.')
        editor.tabs.setCurrentIndex(selected)

    def review_toolkit(self, window, backend, dimensions, prefix):
        """Use production handlers with in-memory approvals and inert previews."""
        original, saved_calls = backend.preferences(), copy.deepcopy(backend.saved)
        window.open_settings(page='Maintenance toolkit')
        settings = window._settings_window
        self.viewport(settings, dimensions, prefix + '.toolkit-settings')
        settings.select_page('Maintenance toolkit', load=False)
        panel = settings.maintenance_toolkit_panel
        panel.window.smoke_test = False
        editor = panel.editor
        try:
            self.check(prefix + '.toolkit.no-constructor-actions',
                not any(getattr(backend, name).called for name in OPTIONAL_OPERATIONS if 'toolkit' in name),
                'Opening the toolkit must not save scopes, collect health data, scan files, update or repair anything.')
            self.review_toolkit_choices(editor, settings, dimensions, prefix + '.toolkit-choices',
                screenshot_prefix=prefix + '-toolkit-tab', screenshot_tabs=range(6))
            self.buttons(settings, dimensions, prefix + '.toolkit-actions', list(panel.buttons.values()))
            self.check(prefix + '.toolkit.apply-starts-disabled', not panel.buttons['Apply reviewed cleanup'].isEnabled(),
                'Cleanup Apply must start disabled until an exact matching saved preview is available.')
            editor.tabs.setCurrentIndex(1)
            editor.fields[('application_caches', 'enabled')].setChecked(True)
            editor.cache_apps['discord'].setChecked(True)
            panel.preview()
            self.check(prefix + '.toolkit.unsaved-preview-refused', not backend.toolkit_preview.called
                and 'save' in panel.status.text().lower(), 'An unsaved scope must not authorize even a cache preview.')
            def configure(choices):
                backend.settings['toolkit_settings'] = validate_toolkit(choices)
                return {'schema': 1, 'status': 'saved', 'note': 'Fixture choices saved in memory only.'}
            backend.configure_toolkit.side_effect = configure
            panel.save()
            drain(self.app, lambda: not settings.busy)
            self.check(prefix + '.toolkit.explicit-save', backend.configure_toolkit.call_count == 1
                and backend.settings['toolkit_settings']['application_caches']['apps'] == ['discord']
                and not backend.toolkit_apply.called and not backend.toolkit_preview.called,
                'Save must persist only the selected fixture scope and must not scan or apply cleanup.')
            plan = {'schema': 1, 'id': 'c' * 32, 'complete': True, 'files': [], 'total_bytes': 128,
                    'note': 'Fixture preview: 128 candidate bytes; nothing removed.'}
            backend.toolkit_preview.side_effect = None
            backend.toolkit_preview.return_value = plan
            panel.preview()
            drain(self.app, lambda: not settings.busy)
            self.check(prefix + '.toolkit.preview-enables-exact-apply', backend.toolkit_preview.call_count == 1
                and panel._plans.get('application_caches') == plan
                and panel.buttons['Apply reviewed cleanup'].isEnabled() and not backend.toolkit_apply.called,
                'A completed saved cache preview may enable Apply, while candidate bytes remain distinct from removed bytes.')
            self.screenshot(settings, prefix + '-toolkit-preview')
            with patch('optimus.widgets.maintenance_toolkit_panel.ask_yes_no', return_value=False):
                panel.apply()
            self.check(prefix + '.toolkit.negative-approval', not backend.toolkit_apply.called,
                'Choosing No must preserve the preview and start no cleanup worker.')
            backend.toolkit_apply.side_effect = None
            backend.toolkit_apply.return_value = {'schema': 1, 'status': 'completed', 'deleted_bytes': 128,
                'deleted_count': 1, 'note': 'Fixture only: 128 bytes removed from an in-memory result.'}
            with patch('optimus.widgets.maintenance_toolkit_panel.ask_yes_no', return_value=True):
                panel.apply()
            drain(self.app, lambda: not settings.busy)
            self.check(prefix + '.toolkit.explicit-apply-once', backend.toolkit_apply.call_count == 1
                and backend.toolkit_apply.call_args.args[:2] == ('application_caches', plan)
                and '128' in panel.details.toPlainText(),
                'One explicit Yes must dispatch exactly the reviewed fixture plan and show actual result totals.')
            self.check(prefix + '.toolkit.consumed-plan-disabled', 'application_caches' not in panel._plans
                and not panel.buttons['Apply reviewed cleanup'].isEnabled(),
                'Apply must consume its UI preview so a completed or failed attempt cannot replay a stale token.')
            self.screenshot(settings, prefix + '-toolkit-applied')
            panel._result(plan, origin='application_caches', requested_scope=editor.choices(validate=False))
            editor.tabs.setCurrentIndex(3)
            self.check(prefix + '.toolkit.preview-tab-ownership', 'recovery_retention' not in panel._plans
                and not panel.buttons['Apply reviewed cleanup'].isEnabled(),
                'An app-cache preview must never authorize the recovery-expiry tab after navigation.')
            editor.tabs.setCurrentIndex(1)
            requested = editor.choices(validate=False)
            editor.fields[('application_caches', 'min_age_days')].setValue(14)
            panel._result(plan, origin='application_caches', requested_scope=requested)
            self.check(prefix + '.toolkit.changed-scope-invalidates-preview', not panel._plans
                and not panel.buttons['Apply reviewed cleanup'].isEnabled(),
                'Editing a scope or receiving an older asynchronous preview must leave Apply disabled.')
            backend.toolkit_archive_report.side_effect = None
            backend.toolkit_archive_report.return_value = {'schema': 1, 'status': 'archived',
                'note': 'Fixture last-report copy archived in memory only; no file was created.'}
            archive = panel.buttons.get('Archive last report copy')
            if archive is not None:
                archive.click()
                drain(self.app, lambda: not settings.busy)
            self.check(prefix + '.toolkit.explicit-report-archive', archive is not None
                and backend.toolkit_archive_report.call_count == 1
                and backend.toolkit_archive_report.call_args.args == (),
                'Archive must request only the backend-owned last eligible report, without accepting arbitrary caller-supplied report data.')
            self.check(prefix + '.toolkit.no-other-actions', not backend.toolkit_integrity.called
                and not backend.toolkit_resume.called and not backend.toolkit_check.called
                and not backend.toolkit_observe.called,
                'Cache fixtures must not trigger repair, update resumption, health sampling or unrelated workers.')
        finally:
            panel.shutdown()
            settings.busy = False
            settings.close()
            backend.settings, backend.saved = original, saved_calls
            # Later independent worker/revert scenarios assert no optional
            # actions of their own; do not leak this scenario's explicit
            # in-memory approvals into their call-history assertions.
            for name in OPTIONAL_OPERATIONS:
                if 'toolkit' in name:
                    setattr(backend, name, Mock(side_effect=AssertionError('Only explicitly requested fixture operations may run.')))

    def review_speed(self, window, backend, dimensions, prefix):
        window.open_settings(page='Settings')
        settings = window._settings_window
        self.viewport(settings, dimensions, prefix + '.settings')
        self.review_navigation(settings, dimensions, prefix)
        panel = settings.speed_enhancements_panel
        panel.window.smoke_test = False  # Writes still target in-memory fixtures only.
        self.buttons(settings, dimensions, prefix + '.speed', [panel.save_button, panel.review_button,
            panel.apply_button, panel.history_button, panel.restore_button])
        self.check(prefix + '.speed.no-implicit-actions', backend.apply_speed_enhancements.call_count == 0
            and backend.speed_enhancements_scan.call_count == 0,
            'Opening Settings and changing pages must not apply or scan speed policies automatically.')
        self.screenshot(settings, prefix + '-speed-controls')
        panel.sync_settings({'speed_enhancements_enabled': False})
        panel.enabled.setChecked(True)
        panel.apply_now()
        self.check(prefix + '.speed.unsaved-approval', not panel.apply_button.isEnabled()
            and backend.apply_speed_enhancements.call_count == 0 and 'save' in panel.status.text().lower(),
            'An unsaved enabled checkbox must not authorize Apply now.')
        panel.restore_selected()
        self.check(prefix + '.speed.no-empty-restore', not panel.restore_button.isEnabled()
            and backend.restore_speed_enhancements.call_count == 0,
            'Restore must require an exact recorded selection.')
        panel.sync_settings({'speed_enhancements_enabled': True})
        entered = threading.Event()

        def apply(*, progress_callback, cancel_event):
            entered.set()
            progress_callback({'percentage': 40, 'description': 'Fixture policy waits for cancellation.'})
            if not cancel_event.wait(10):
                raise RuntimeError('Fixture cancellation was not delivered.')
            return dict(speed_report('cancelled'), summary='Cancelled; 0 applied; 1 deferred.')

        backend.apply_speed_enhancements.side_effect = apply
        panel.apply_now()
        drain(self.app, entered.is_set)
        self.check(prefix + '.speed.busy-controls', settings.busy and not panel.apply_button.isEnabled()
            and not panel.enabled.isEnabled() and panel.cancel_button.isVisible(),
            'An active speed operation must prevent duplicate writes and expose cancellation.')
        panel.apply_now()
        self.check(prefix + '.speed.single-worker', backend.apply_speed_enhancements.call_count == 1,
            'Repeated Apply requests must not create concurrent workers.')
        self.check(prefix + '.speed.close-guard', settings.close() is False,
            'Settings must retain the active operation when Close is requested.')
        panel.cancel_button.click()
        drain(self.app, lambda: not settings.busy)
        self.check(prefix + '.speed.cancel-completes', panel._cancel.is_set() and panel.cancel_button.isHidden()
            and panel.apply_button.isEnabled(), 'Cancellation must return the panel to an usable idle state.')
        panel._show_report(speed_report())
        shown = panel.status.text() + '\n' + panel.details.toPlainText()
        self.check(prefix + '.speed.deferred-honesty', '0 applied' in panel.status.text()
            and '1 deferred' in panel.status.text() and 'unavailable' in shown
            and not panel.restore_button.isEnabled(),
            'A deferred fixture policy must remain deferred, with no fabricated applied enhancement or restore authority.')
        self.screenshot(settings, prefix + '-speed-deferred')
        settings.close()

    def review_launch(self, window, backend, dimensions, prefix):
        """Render the real launch dialog; Adjust is the only simulated choice."""
        viewport = (480, 400) if dimensions == VIEWPORTS[0] else (760, 660)
        saved = backend.preferences()
        saved.update(cleanup_enabled=True, cleanup_age_days=0, m365_debloat_enabled=True,
            consumer_debloat_enabled=True, consumer_debloat_package_names=['Microsoft.Copilot'],
            browser_cookies_enabled=True, browser_history_enabled=True,
            browser_cleanup_browsers=['chrome', 'opera'], browser_keep_domains=['example.com'],
            privacy_disable_clipboard_sync_enabled=True, privacy_disable_recall_snapshots_enabled=True)
        original = backend.preferences()

        def inspect(dialog):
            self.viewport(dialog, viewport, prefix + '.launch-review')
            controls = {button.text(): button for button in dialog.findChildren(QPushButton)}
            self.buttons(dialog, viewport, prefix + '.launch-review', list(controls.values()))
            negative, positive = controls.get('Adjust settings'), controls.get('Auto Clean')
            self.check(prefix + '.launch-review.negative-default', negative is not None
                and positive is not None and negative.isDefault() and not positive.autoDefault(),
                'The actual per-launch warning must visibly offer Auto Clean and default to Adjust settings.')
            text = dialog.findChild(QPlainTextEdit)
            shown = text.toPlainText() if text is not None else ''
            self.check(prefix + '.launch-review.actual-warning', text is not None and text.isReadOnly()
                and 'Microsoft 365 hub/companion' in shown and 'Microsoft.Copilot' in shown
                and 'cookies' in shown and 'sign you out' in shown and 'example.com' in shown
                and 'permanently deletes previous Recall snapshots' in shown
                and 'cannot recover deleted snapshots' in shown
                and 'local clipboard history is unchanged' in shown,
                'Real saved-action text must disclose selected app removals, browser sign-out and irreversible Recall snapshot deletion.')
            self.check(prefix + '.launch-review.scroll-access', text is not None
                and text.height() > 80 and (viewport[0] > 480 or text.verticalScrollBar().maximum() > 0),
                'A narrow review must keep the action buttons visible while its complete warning remains scrollable.')
            self.screenshot(dialog, prefix + '-launch-review')
            if negative is not None:
                negative.click()
            return QDialog.Accepted

        with patch('PySide6.QtWidgets.QDialog.exec', inspect):
            choice = ask_launch_review(window, saved)
        self.check(prefix + '.launch-review.no-implicit-actions', choice == 'adjust_settings'
            and backend.preferences() == original and not backend.analysis_start.called
            and not backend.optimize.called
            and not any(getattr(backend, name).called for name in OPTIONAL_OPERATIONS),
            'Rendering and choosing Adjust must not save preferences, collect data, start cleanup or activate optional services.')

    def review_optional_tools(self, window, backend, dimensions, prefix):
        """Inspect production panels with inert services and an unsupported backend."""
        window.open_settings(page='Settings')
        settings = window._settings_window
        self.viewport(settings, dimensions, prefix + '.optional-settings')
        self.check(prefix + '.optional.no-constructor-actions',
            not any(getattr(backend, name).called for name in OPTIONAL_OPERATIONS),
            'Constructing Smart Cleaning, Recovery and File utilities panels must not scan, save, start monitors or mutate files.')
        for page, attribute, controls in (
            ('Smart cleaning', 'smart_maintenance_panel', ('save_button', 'preview_button', 'pause_button')),
            ('File utilities', 'file_utilities_panel', ('encrypt_button', 'decrypt_button', 'split_button', 'join_button')),
            ('Recovery', 'recovery_panel', ('driver_refresh', 'driver_export', 'driver_rollback', 'backup_verify',
                                           'restore_refresh', 'restore_create', 'restore_delete', 'restore_open'))):
            settings.select_page(page, load=False)
            panel = getattr(settings, attribute)
            self.buttons(settings, dimensions, prefix + '.optional.' + attribute,
                [getattr(panel, name) for name in controls])
            self.screenshot(settings, prefix + '-' + attribute.replace('_', '-'))
        smart = settings.smart_maintenance_panel
        self.check(prefix + '.optional.smart-stopped-honesty', 'stopped' in smart.summary.text().lower()
            and not backend.activate_smart_maintenance.called and not backend.configure_smart_maintenance.called,
            'The Smart panel must report stopped fixture monitoring without activating or saving it.')
        files = settings.file_utilities_panel
        self.check(prefix + '.optional.file-explicit-selection', files._plan is None
            and not files.overwrite_button.isEnabled() and 'No files have been inspected or changed' in files.status.text(),
            'File utilities must start without a file selection, overwrite plan or fabricated completed action.')
        unsupported = RecoveryPanel(SimpleNamespace(backend=SimpleNamespace(), busy=False, smoke_test=False))
        try:
            self.viewport(unsupported, dimensions, prefix + '.recovery-unsupported')
            controls = (unsupported.driver_refresh, unsupported.driver_export, unsupported.driver_rollback,
                unsupported.backup_verify, unsupported.restore_refresh, unsupported.restore_create,
                unsupported.restore_delete, unsupported.restore_open)
            self.check(prefix + '.optional.recovery-unsupported-disabled', all(not control.isEnabled() for control in controls)
                and unsupported._driver_plan is None and unsupported._restore_plan is None,
                'A backend with no recovery APIs must expose no enabled mutation or inventory operation.')
            unsupported.refresh_drivers()
            self.check(prefix + '.optional.recovery-unsupported-honesty', 'unavailable' in unsupported.status.text().lower()
                and 'No operation was started' in unsupported.status.text(),
                'An unsupported direct request must report unavailable and never pretend recovery completed.')
            self.screenshot(unsupported, prefix + '-recovery-unsupported')
        finally:
            unsupported.shutdown()
            unsupported.close()
            unsupported.deleteLater()
            drain(self.app)
        self.check(prefix + '.optional.no-navigation-actions',
            not any(getattr(backend, name).called for name in OPTIONAL_OPERATIONS),
            'Reviewing optional pages and disabled controls must leave every operation counter at zero.')
        settings.close()

    def review_additional_workers(self, window, backend, dimensions, prefix):
        """Exercise production polling/reflow with named cached fixture workers."""
        jobs = [
            {'id': 'driver_backup', 'title': 'Driver backup', 'status': 'running',
             'description': 'Hashing the exported fixture driver packages', 'current': None, 'total': None},
            {'id': 'system_restore', 'title': 'System Restore', 'status': 'needs_review',
             'description': 'Fixture provider unavailable; no restore point was created', 'current': None, 'total': None},
            {'id': 'file_tools', 'title': 'Verify file parts', 'status': 'completed',
             'description': 'Two disposable fixture parts matched their manifest', 'current': 2, 'total': 2}]
        progress = OptimizationProgressWindow(window, threading.Event())
        original = backend.worker_status.return_value
        backend.worker_status.return_value = jobs
        try:
            progress.update_progress({'stage': 'Inspect current resource usage', 'percentage': 10,
                'description': 'Production status cards are displaying cached fixtures only.', 'jobs': []})
            progress._refresh_worker_elapsed()
            self.viewport(progress, dimensions, prefix + '.additional-workers')
            cards = progress.worker_cards
            self.check(prefix + '.additional-workers.actual-poll', len(cards) == 7
                and all(identity in cards for identity in ('driver_backup', 'system_restore', 'file_tools'))
                and backend.worker_status.called,
                'The real status poll must add named optional workers without replacing the four pinned core cards.')
            self.check(prefix + '.additional-workers.count-honesty',
                'No item count' in cards['driver_backup'].progress.format()
                and 'No item count' in cards['system_restore'].progress.format()
                and cards['system_restore'].status.text() == 'Needs review'
                and cards['file_tools'].progress.maximum() == 2 and cards['file_tools'].progress.value() == 2,
                'Unknown item counts and unavailable recovery remain explicit; only the fixture with a real count shows 2/2.')
            progress.details_toggle.setChecked(True)
            drain(self.app)
            grid = progress.extra_worker_grid
            for width, expected in ((440, 1), (1000, 3)):
                grid.resize(width, grid.height())
                grid.reflow(force=True)
                self.check(prefix + f'.additional-workers.reflow-{expected}', grid._columns == expected
                    and grid.grid.getItemPosition(2)[:2] == (2 // expected, 2 % expected)
                    and progress.worker_grid._columns == 2,
                    'Additional worker cards must reflow through the production grid, without opening another window.',
                    evidence={'requested_grid_width': width, 'columns': grid._columns,
                              'third_optional_card_position': list(grid.grid.getItemPosition(2))})
            drain(self.app)

            self.screenshot(progress, prefix + '-additional-workers')
            settings = window._settings_window
            settings.select_page('Workers', load=False)
            board = settings.worker_board
            board.refresh()
            self.viewport(settings, dimensions, prefix + '.worker-board')
            self.check(prefix + '.additional-workers.board-poll', set(board.grid.cards) == {job['id'] for job in jobs}
                and 'Needs review' == board.grid.cards['system_restore'].status.text(),
                'The Workers settings page must display the same cached optional workers without starting operations.')
            self.screenshot(settings, prefix + '-worker-board')
            settings.close()
            self.check(prefix + '.additional-workers.no-operation',
                not any(getattr(backend, name).called for name in OPTIONAL_OPERATIONS),
                'Polling worker status and resizing cards must never dispatch an optional operation.')
        finally:
            backend.worker_status.return_value = original
            progress.completed = True
            progress.spinner.stop()
            progress.close()
            progress.deleteLater()
            drain(self.app)

    def review_worker_controls_and_metrics(self, window, backend, dimensions, prefix):
        """Production item progress/navigation and cached metrics; no sampler."""
        hub, cursors = backend.navigation, {}
        hub.begin('c' * 32)
        for identity, title in (('maintenance', 'Maintenance'), ('software_updates', 'App updates'),
                                ('driver_updates', 'Driver updates')):
            cursor = hub.cursor(identity, title)
            cursor.begin_item(identity + ':previous', title + ' prior fixture check', kind='check')
            cursor.finish('completed', mutation_started=False, outcome_known=True)
            cursor.begin_item(identity + ':current', title + ' current fixture item', kind='mutation')
            cursors[identity] = cursor
        progress = OptimizationProgressWindow(window, threading.Event())
        cached = SimpleNamespace(start=Mock(), stop=Mock(), status=Mock(return_value={
            'computer': {'cpu_percent': 73.5, 'cpu_frequency_mhz': 3200, 'memory_percent': 42.},
            'network': {'kind': 'wifi', 'adapter': 'Fixture radio', 'receive_mbps': 8., 'send_mbps': 1.,
                'link_mbps': 866., 'is_up': True, 'internet_state': 'unverified',
                'reason': 'Fixture passive adapter traffic. Internet capacity is unverified.'},
            'workers': {'maintenance': {'cpu_percent': 2.5, 'reason': 'Fixture Optimus thread only.'},
                'software_updates': {'cpu_percent': 0., 'reason': 'Fixture thread waiting on an external installer.'},
                'driver_updates': {'cpu_percent': None, 'reason': 'No observed thread interval yet.'}}}))
        try:
            self.viewport(progress, dimensions, prefix + '.worker-controls')
            self.check(prefix + '.worker-controls.no-live-sampler', progress._live_metrics_service is None,
                'Smoke-test progress must not construct or start a machine metrics sampler.')
            progress._live_metrics_service = cached
            state = {'stage': 'Fixture maintenance', 'percentage': 37, 'stage_status': 'running',
                'description': 'Removing approved Fixture consumer app; fixture display only.',
                'resource_totals': {'removed_known': True, 'removed_bytes': 157286400, 'removed_files': 137},
                'item_progress': {'key': 'fixture-maintenance', 'label': 'Fixture consumer app',
                                  'phase': 'uninstall', 'percent': 52.},
                'jobs': [{'id': 'software_updates', 'status': 'installing', 'current': 1, 'total': 4,
                          'description': 'Download approved Fixture.AppOne.',
                          'resource_totals': {'installed_known': True, 'installed_items': 1,
                              'downloaded_known': True, 'downloaded_bytes': 83886080, 'downloaded_partial': True},
                          'item_progress': {'key': 'fixture-app-one', 'label': 'Fixture.AppOne',
                                            'phase': 'download', 'percent': 25.}},
                         {'id': 'driver_updates', 'status': 'waiting_for_installer', 'current': 0, 'total': 2,
                          'description': 'Waiting for the fixture app installer.',
                          'item_progress': {'key': 'fixture-driver', 'label': 'Fixture.Network driver',
                                            'phase': 'waiting', 'percent': None}}]}
            progress.update_progress(state)
            progress._update_live_metrics()
            progress.worker_navigation.refresh()
            cards = progress.worker_cards
            self.check(prefix + '.worker-controls.three-controls', all(set(cards[identity].navigation_buttons)
                == {'back', 'next', 'cancel'} and all(button.isEnabled() and button.accessibleName()
                    for button in cards[identity].navigation_buttons.values()) for identity in cursors),
                'Each of the three live workers must expose labelled Back, Next and Cancel controls.')
            self.buttons(progress, dimensions, prefix + '.worker-controls',
                [button for identity in cursors for button in cards[identity].navigation_buttons.values()])
            self.check(prefix + '.item-progress.current-item', cards['maintenance'].activity_ring.value_percent == 52
                and cards['software_updates'].activity_ring.value_percent == 25
                and cards['driver_updates'].activity_ring.value_percent is None
                and cards['software_updates'].activity_ring.accessibleName() == 'Current item progress'
                and 'download' in cards['software_updates'].activity_ring.accessibleDescription().casefold()
                and '37%' in cards['maintenance'].completion.text()
                and cards['software_updates'].activity_ring.health != 'error'
                and cards['driver_updates'].activity_ring.health == 'waiting',
                'Each ring must use the named current item phase, independently of CPU and overall/queue progress; an unknown driver percentage stays unavailable.')
            self.check(prefix + '.item-progress.uninstall-value',
                cards['maintenance'].status.text() == 'Uninstalling · 52%'
                and cards['maintenance'].activity_ring.value_text() == '52%'
                and cards['maintenance'].activity_ring.phase_caption == 'Uninstall'
                and cards['maintenance'].activity_ring.accessibleDescription().startswith('Uninstall: 52%.')
                and 'Fixture consumer app' in cards['maintenance'].activity_ring.accessibleDescription()
                and cards['maintenance'].completion.text() == 'Overall: 37%',
                'The named consumer-app uninstall must show its reported 52% in status, ring and accessibility, independently of the maintenance workflow 37%.')
            self.check(prefix + '.worker-totals.confirmed-amounts',
                'Removed: 150.0 MiB' in cards['maintenance'].totals.toolTip()
                and '137 files' in cards['maintenance'].totals.toolTip()
                and 'Completed installs: 1 app' in cards['software_updates'].totals.toolTip()
                and 'Downloaded: 80.0 MiB observed' in cards['software_updates'].totals.toolTip()
                and 'Installs: not reported' in cards['driver_updates'].totals.toolTip()
                and cards['software_updates'].status.text() == 'Downloading'
                and '— downloading' in progress.background_status.text(),
                'Worker totals must show confirmed removed-file lengths, successful installed items and observed transfer bytes separately; unknown drivers cannot acquire a fabricated zero or installed size.')
            strip = progress.live_system_status
            self.check(prefix + '.metrics.system-network', all(text in strip.computer.text() for text in ('73.5%', '42.0%', '3.20 GHz'))
                and all(text in strip.network.text() for text in ('Wi-Fi', '8.00 Mbps', '866 Mbps', 'unverified')),
                'The computer/network strip must show cached CPU, RAM, clock, passive Mbps and explicit Internet uncertainty.')
            progress.content_scroll.verticalScrollBar().setValue(0)
            drain(self.app)
            self.screenshot(progress, prefix + '-worker-item-progress')

            def app_phase(key, label, phase, percent, *, current=1):
                event = copy.deepcopy(state)
                event['jobs'][0].update(current=current,
                    description=phase.title() + ' approved ' + label + '.',
                    item_progress={'key': key, 'label': label, 'phase': phase, 'percent': percent})
                progress.update_progress(event)

            app_phase('fixture-app-one', 'Fixture.AppOne', 'install', None)
            self.check(prefix + '.item-progress.phase-reset',
                cards['software_updates'].activity_ring.value_percent is None
                and cards['software_updates'].activity_ring.value_text() == '—'
                and cards['software_updates'].activity_ring.phase_caption == 'Install'
                and cards['software_updates'].status.text() == 'Installing · percentage unavailable',
                'A new install phase without native progress must clear the previous download 25%, not inherit it.')
            app_phase('fixture-app-one', 'Fixture.AppOne', 'install', 75.)
            self.check(prefix + '.item-progress.phase-value',
                cards['software_updates'].activity_ring.value_percent == 75
                and cards['software_updates'].activity_ring.value_text() == '75%'
                and cards['software_updates'].activity_ring.phase_caption == 'Install'
                and cards['software_updates'].activity_ring.accessibleDescription().startswith('Install: 75%.')
                and cards['software_updates'].status.text() == 'Installing · 75%'
                and cards['software_updates'].progress.value() == 1
                and cards['software_updates'].progress.maximum() == 4,
                'The current install 75% must remain distinct from one of four processed packages.')
            cached.status.return_value['workers']['software_updates']['cpu_percent'] = 98.
            progress._update_live_metrics()
            self.check(prefix + '.item-progress.cpu-isolation',
                cards['software_updates'].activity_ring.value_percent == 75
                and cards['maintenance'].activity_ring.value_percent == 52
                and cards['driver_updates'].activity_ring.value_percent is None,
                'Later worker CPU observations must never overwrite current-item percentages or fill an unknown ring.')
            app_phase('fixture-app-one', 'Fixture.AppOne', 'install', 100.)
            app_phase('fixture-app-two', 'Fixture.AppTwo', 'download', 0., current=2)
            self.check(prefix + '.item-progress.next-package-reset',
                cards['software_updates'].activity_ring.value_percent == 0
                and cards['software_updates'].activity_ring.value_text() == '0%'
                and 'Fixture.AppTwo' in cards['software_updates'].activity_ring.accessibleDescription(),
                'The next package must begin at its reported 0%, independently of the previous package 100% and queue counts.')
            drain(self.app)
            self.screenshot(progress, prefix + '-worker-item-progress-reset')
            app_phase('fixture-app-two', 'Fixture.AppTwo', 'uninstall', None, current=3)
            self.check(prefix + '.item-progress.unknown',
                cards['software_updates'].activity_ring.value_percent is None
                and cards['software_updates'].activity_ring.value_text() == '—'
                and cards['software_updates'].activity_ring.active,
                'An active package without native percentage must use an indeterminate ring; reduced motion can stop animation without inventing a percentage.')
            self.check(prefix + '.item-progress.uninstall-unknown',
                cards['software_updates'].status.text() == 'Uninstalling · percentage unavailable'
                and '— uninstalling' in progress.background_status.text()
                and cards['software_updates'].activity_ring.phase_caption == 'Uninstall'
                and cards['software_updates'].activity_ring.accessibleDescription().startswith('Uninstall: —.')
                and 'indeterminate' in cards['software_updates'].activity_ring.accessibleDescription()
                and cards['software_updates'].activity_ring.value_percent is None,
                'An opaque uninstall must have an explicit uninstall label and accessible unknown-progress explanation; queue counts cannot produce a percentage.')
            self.check(prefix + '.item-progress.queue-isolation',
                cards['software_updates'].progress.value() == 3
                and cards['software_updates'].progress.maximum() == 4
                and cards['software_updates'].activity_ring.value_percent is None,
                'Three of four processed queue entries must not fabricate 75% progress for the current package.')
            drain(self.app)
            self.screenshot(progress, prefix + '-worker-item-progress-unknown')
            stale = dict(cards['software_updates']._navigation_state)
            cursors['software_updates'].phase('waiting_for_installer')
            progress.worker_navigation.request('software_updates', 'next', stale)
            self.check(prefix + '.worker-controls.stale-revision', cursors['software_updates'].pending is None
                and backend.navigation_requests[-1][2] == stale['revision'],
                'A stale click must submit its old revision and be rejected instead of retargeting the new item phase.')
            cards['software_updates'].navigation_buttons['back'].click()
            self.check(prefix + '.worker-controls.history-only', cursors['software_updates'].view_index is not None
                and not cursors['software_updates'].local_requested()
                and 'prior fixture check' in cards['software_updates'].navigation_note.text(),
                'Back must show the recorded prior item without rerunning or undoing its changes.')
            self.screenshot(progress, prefix + '-worker-history')
            cards['software_updates'].navigation_buttons['next'].click()
            self.check(prefix + '.worker-controls.history-forward', cursors['software_updates'].view_index is None
                and not cursors['software_updates'].local_requested(),
                'Next while viewing history must return to the live item without cancelling it.')
            cards['software_updates'].navigation_buttons['next'].click()
            self.check(prefix + '.worker-controls.pending-local', cursors['software_updates'].local_requested()
                and cursors['software_updates'].pending['item_key'] == 'software_updates:current'
                and all(not button.isEnabled() for button in cards['software_updates'].navigation_buttons.values())
                and cards['driver_updates'].navigation_buttons['next'].isEnabled() and not progress.cancel.is_set(),
                'Next must bind to the exact current app item, disable duplicate requests, and leave other workers/global cancellation unchanged.')
            self.screenshot(progress, prefix + '-worker-skip-pending')
            old_session = dict(cards['driver_updates']._navigation_state)
            hub.end('completed')
            hub.begin('d' * 32)
            hub.cursor('driver_updates').begin_item('new-run', 'Different workflow item')
            progress.worker_navigation.request('driver_updates', 'cancel', old_session)
            self.check(prefix + '.worker-controls.stale-session', not hub.cursor('driver_updates').local_requested()
                and backend.navigation_requests[-1][0] == old_session['session_id'],
                'A command captured in an old session must never cancel a different workflow.')
            self.check(prefix + '.metrics.fixture-only', not cached.start.called and cached.status.called
                and not backend.optimize.called and not backend.apply_available_fixes.called,
                'Review metrics must use only the injected cached payload; navigation and rendering must not start maintenance or a live sampler.')
        finally:
            hub.end('completed')
            progress.completed = True
            progress._worker_elapsed_timer.stop()
            progress.close()
            progress.deleteLater()
            drain(self.app)

    def review_maintenance_progress(self, window, backend, dimensions, prefix):
        """Completed policy/file decisions are distinct from opaque discovery."""
        progress = OptimizationProgressWindow(window, threading.Event())
        try:
            self.viewport(progress, dimensions, prefix + '.maintenance-progress')
            description = ('Privacy controls (3/9 checked). Three policies are not applicable on this fixture edition; '
                'no unsupported policy was applied. Required Windows diagnostics and application privacy choices remain separate.')
            progress.update_progress({'stage': 'Apply saved privacy controls', 'percentage': 29,
                'stage_status': 'running', 'description': description,
                'item_progress': {'key': 'privacy:controls', 'label': 'Privacy controls (3/9 checked)',
                                  'phase': 'verify', 'percent': 100 / 3},
                'jobs': [{'id': 'driver_updates', 'status': 'scanning',
                          'description': 'Querying Windows Update and present devices; native search has not reported a percentage.'}]})
            maintenance, driver = (progress.worker_cards[key] for key in ('maintenance', 'driver_updates'))
            self.check(prefix + '.maintenance-progress.privacy-checks',
                maintenance.activity_ring.value_text() == '33%'
                and maintenance.activity_ring.phase_caption == 'Verify'
                and maintenance.completion.text() == 'Overall: 29%'
                and '3/9 checked' in maintenance.activity_ring.accessibleDescription()
                and maintenance.details.text() == description,
                'Privacy progress must report durably checked selected-policy decisions; unavailable controls are not presented as applied, and the whole workflow retains its own percentage.')
            drain(self.app)
            effective_summary = (progress.background_status if progress.background_status.isVisibleTo(progress)
                                 else progress.description)
            reveal_control(effective_summary, progress, self.app)
            drain(self.app)
            labels = (effective_summary,)
            self.check(prefix + '.maintenance-progress.description-fit',
                progress.description.text() == description and progress.description.toolTip() == description
                and progress.description.accessibleDescription() == description
                and description in progress.analysis_panel.toolTip()
                and description in progress.analysis_panel.accessibleDescription()
                and all(len(label.visible_text.splitlines()) <= 2
                    and label.height() >= label.fontMetrics().lineSpacing() * len(label.visible_text.splitlines())
                    and control_geometry(label, progress)['reachable']
                    and all(label.fontMetrics().horizontalAdvance(line) <= label.contentsRect().width()
                        for line in label.visible_text.splitlines()) for label in labels)
                and worker_reason_fits(maintenance, progress, self.app) and maintenance.details.toolTip() == description
                and maintenance.details.accessibleDescription() == description
                and description in progress.worker_details.toPlainText(),
                'A bounded effective status remains visible; the full foreground description is retained in the analysis tooltip, accessible text and transcript when background status replaces it.')
            self.check(prefix + '.maintenance-progress.driver-scan-unknown',
                driver.activity_ring.value_text() == '—' and driver.activity_ring.active
                and driver.activity_ring.phase_caption == 'Scan'
                and driver.completion.text() == 'Overall: —',
                'An opaque driver search must name Scan and stay indeterminate; elapsed time and an empty offer count are not a percentage.')
            progress.content_scroll.verticalScrollBar().setValue(0)
            drain(self.app)
            self.screenshot(progress, prefix + '-maintenance-privacy-progress')
            progress.update_progress({'stage': 'Clean temporary files', 'percentage': 30,
                'stage_status': 'running',
                'description': 'Discovering eligible files; the total is not known yet.',
                'item_progress': {'key': 'cleanup:fixture-plan', 'label': 'Cleanup preview',
                                  'phase': 'scan', 'percent': None},
                'jobs': [{'id': 'driver_updates', 'status': 'scanning',
                    'description': 'Present-device inventory is still being read.',
                    'item_progress': {'key': 'driver-query:fixture', 'label': 'Present-device inventory',
                                      'phase': 'device_query', 'percent': None}}]})
            self.check(prefix + '.maintenance-progress.cleanup-phase-reset',
                maintenance.activity_ring.value_text() == '—'
                and maintenance.activity_ring.phase_caption == 'Scan'
                and maintenance.activity_ring.active
                and maintenance.completion.text() == 'Overall: 30%'
                and driver.activity_ring.value_text() == '—',
                'Starting cleanup discovery must clear the previous privacy fraction; unknown scan totals must remain unknown until the selected preview actually completes.')
            drain(self.app)
            self.screenshot(progress, prefix + '-maintenance-cleanup-discovery')
            progress.update_progress({'stage': 'Clean temporary files', 'percentage': 30,
                'stage_status': 'running', 'description': '3/8 preview-approved files checked; 2 removed, 1 preserved.',
                'item_progress': {'key': 'cleanup:fixture-plan', 'label': 'Cleanup file checks',
                                  'phase': 'cleanup', 'percent': 37.5}})
            self.check(prefix + '.maintenance-progress.cleanup-file-fraction',
                maintenance.activity_ring.value_text() == '37%'
                and maintenance.activity_ring.phase_caption == 'Clean'
                and maintenance.completion.text() == 'Overall: 30%'
                and 'preserved' in progress.description.text(),
                'Cleanup may count checked approved files, including preserved ones, without claiming that every checked file was removed.')
            self.check(prefix + '.maintenance-progress.fixture-only', progress._live_metrics_service is None
                and not backend.optimize.called and not backend.apply_available_fixes.called,
                'These transitions use in-memory event fixtures, never a host cleanup, Windows query or metrics sampler.')
        finally:
            progress.completed = True
            progress._worker_elapsed_timer.stop()
            progress.close()
            progress.deleteLater()
            drain(self.app)

    def review_app_rules(self, backend, dimensions, prefix):
        from optimus.widgets.app_rules_editor import AppRulesEditor, UPDATE_CHOICES, PRESENCE_CHOICES
        from optimus.widgets.theme import build_qss
        from PySide6.QtWidgets import QLabel, QVBoxLayout
        original = backend.preferences()
        settings = dict(original, software_updates_enabled=False, software_app_rules=[])
        dialog = QDialog()
        dialog.setStyleSheet(build_qss('cyber'))
        body = QVBoxLayout(dialog)
        editor = AppRulesEditor(settings, native=self.system != 'win32', parent=dialog)
        body.addWidget(editor)
        try:
            self.viewport(dialog, dimensions, prefix + '.app-rules')
            self.check(prefix + '.app-rules.exact-choices', {value for _, value in UPDATE_CHOICES}
                == {'follow_global', 'always_update', 'always_ignore'} and {value for _, value in PRESENCE_CHOICES}
                == {'keep_current', 'keep_installed', 'keep_uninstalled'},
                'Per-app update and installed-state choices must be explicit and separate.')
            source, identity = ('winget', 'Fixture.Reader') if self.system == 'win32' else ('apt', 'apt:fixture-reader')
            editor.set_candidates([{'id': identity, 'source': source, 'name': 'Disposable fixture reader'}])
            editor.table.selectRow(0)
            editor.update_choice.setCurrentIndex(editor.update_choice.findData('always_update'))
            if self.system == 'win32':
                editor.presence_choice.setCurrentIndex(editor.presence_choice.findData('keep_uninstalled'))
            draft = editor.apply_to(settings)
            self.check(prefix + '.app-rules.master-off-draft', draft['software_updates_enabled'] is False
                and backend.preferences() == original and not backend.optimize.called
                and (draft['software_app_rules'][0]['update_policy'] == 'always_ignore' if self.system == 'win32'
                     else not editor.presence_choice.isEnabled()),
                'Editing is draft-only; the updater master remains off, uninstall implies ignore, and unsupported native presence is disabled.')
            notes = ' '.join(label.text() for label in editor.findChildren(QLabel)).casefold()
            self.check(prefix + '.app-rules.presence-warning', 'each maintenance run' in notes
                and 'app-local data' in notes and 'does not restore' in notes and 'agreements' in notes,
                'App rules must disclose repeated application, app-local data removal, limits of reinstall recovery and saved agreements.')
            self.screenshot(dialog, prefix + '-app-policy-choices')
        finally:
            dialog.close()
            dialog.deleteLater()
            drain(self.app)

    def review_revert(self, window, backend, dimensions, prefix):
        window.open_revert()  # Smoke construction never queues inventory.
        dialog = window._revert_dialog
        original = window.smoke_test
        window.smoke_test = False  # All hooks are still forbidden fixture mocks.
        try:
            dialog._set_inventory({'plan_id': 'a' * 32, 'complete': True, 'items': [
                {'selection_id': 'b' * 32, 'record_id': 'c' * 32, 'provider': 'change',
                 'kind': 'Startup', 'target': 'Disposable fixture registration', 'status': 'applied',
                 'undo_available': True, 'reason': 'Native restorer revalidates this record.'},
                {'selection_id': 'd' * 32, 'record_id': 'e' * 32, 'provider': 'history:runs',
                 'kind': 'Temporary-file deletion', 'target': 'Fixture receipt', 'status': 'completed',
                 'undo_available': False, 'reason': 'No universal automatic undo is available.'}]})
            dialog._controls()
            self.viewport(dialog, dimensions, prefix + '.revert')
            self.buttons(dialog, dimensions, prefix + '.revert',
                [button for button in dialog._buttons if button.isVisible()])
            self.check(prefix + '.revert.explicit-selection', dialog._selected() == []
                and dialog.revert_all_button.isEnabled() and not dialog.revert_selected_button.isEnabled()
                and dialog.close_button.isDefault(),
                'Revert must default to no selection and a non-destructive Close action; available does not mean already restored.')
            dialog.select_all()
            self.check(prefix + '.revert.supported-only', [row['selection_id'] for row in dialog._selected()] == ['b' * 32]
                and not dialog.table.item(1, 0).flags() & Qt.ItemIsUserCheckable,
                'Select all available must exclude the irreversible cleanup receipt.')
            dialog.clear_selection()
            self.screenshot(dialog, prefix + '-revert-history')
            self.check(prefix + '.revert.no-constructor-actions',
                not any(getattr(backend, name).called for name in OPTIONAL_OPERATIONS),
                'Constructing Revert, showing fixture history and selecting rows must never run a scan or undo operation.')
        finally:
            window.smoke_test = original
            dialog.close()

    def review_security_selection(self, window, dimensions, prefix):
        """Render the native table selection that previously looked like two empty boxes."""
        apply = Mock(side_effect=AssertionError('Selection must never apply security changes.'))
        dialog = SecurityReviewDialog(SimpleNamespace(apply_security_recommendation=apply),
            {'recommendations': [{'id': 'fixture-vendor-review',
                'title': 'Review vendor-only and legacy patch sources',
                'reason': 'Disposable fixture: review official provider sources before taking action.'}]}, window)
        try:
            self.viewport(dialog, dimensions, prefix + '.security-selection')
            choice = dialog.selection_control(0)
            item = dialog.table.item(0, 0)
            controls = dialog.table.cellWidget(0, 0).findChildren(QCheckBox)
            self.check(prefix + '.security-selection.one-labeled-control', controls == [choice]
                and choice.text() == 'Review' and item.data(Qt.CheckStateRole) is None
                and not item.flags() & Qt.ItemIsUserCheckable,
                'Each row must have exactly one labeled review checkbox and no native empty table checkbox.')
            self.check(prefix + '.security-selection.fits', choice.width() >= choice.fontMetrics().horizontalAdvance('Review') + 22,
                'The checkbox and Review label must fit without clipping at the requested viewport.')
            self.check(prefix + '.security-selection.no-default-consent', not choice.isChecked()
                and not dialog.apply_button.isEnabled() and not apply.called,
                'Security review must start unselected, without approval or backend calls.')
            self.screenshot(dialog, prefix + '-security-selection-unchecked')
            choice.setChecked(True)
            drain(self.app)
            self.check(prefix + '.security-selection.review-only', dialog.apply_button.isEnabled()
                and dialog.table.item(0, 3).text() == 'Not approved' and not apply.called,
                'Selecting a finding only enables review; the separate Yes or No prompt still controls application.')
            self.screenshot(dialog, prefix + '-security-selection-checked')
        finally:
            dialog.shutdown()
            dialog.close()
            dialog.deleteLater()
            drain(self.app)

    def review_held_app_wait(self, window, dimensions, prefix):
        """A finished skipped app must not appear to own an active driver wait."""
        from optimus.parallel_updates import ProgressMux, update_completion_state, installer_barrier
        from optimus.update_holds import held_update_result
        from optimus.update_scan_evidence import with_app_scan
        package = {'id': 'Fixture.HeldEditor', 'version': '1.0', 'available': '1.1', 'source': 'winget'}
        hold = {'id': package['id'], 'available_version': '1.1',
                'reason': 'The reviewed fixture release had an inconsistent installer version.'}
        held = held_update_result(package, hold)
        result = with_app_scan({'scan': {'source': 'winget', 'exitCode': 0, 'structured': True,
                'updates': [package], 'source_reported_offers_count': 3,
                'excluded': ['Two fixture offers have unsupported version metadata.']},
            'items': [{'id': package['id'], 'status': 'skipped', 'result': held}],
            'failed_items': 2, 'held_count': 1, 'held_ids': [package['id']],
            'automatic_update_holds': [{'id': package['id'], 'available_version': '1.1', 'reason': held['note']}],
            'deferred_ids': [], 'stop_reason': '', 'installer_started': False,
            'outcomeKnown': True, 'running': False})
        progress = OptimizationProgressWindow(window, threading.Event())
        try:
            mux = ProgressMux(progress.update_progress)
            mux({'stage': 'Independent fixture maintenance', 'percentage': 44})
            state = update_completion_state(result)
            mux.background('needs_review', state)
            mux.background('installing', {'description': 'Install approved Fixture.Network driver',
                'current': 1, 'total': 3}, job_id='driver_updates')
            mux.wait_for_updates('Optimize eligible internal drives')
            self.viewport(progress, dimensions, prefix + '.held-app-finished')
            cards = progress.worker_cards
            app_card = cards['software_updates']
            self.check(prefix + '.held-app-finished.no-false-block',
                installer_barrier(result) is None and state.get('worker_finished') is True
                and state.get('continuation_blocked') is False
                and state.get('presentation_status') == 'finished_with_skips'
                and 'finished' in app_card.status.text().casefold()
                and 'skip' in app_card.status.text().casefold()
                and app_card.activity_ring.health == 'waiting',
                'A known held app must be shown as a finished skipped queue, not an active blocker or failed installer.')
            self.check(prefix + '.held-app-finished.coverage-honesty',
                result['app_scan']['complete'] is False and not result['app_scan']['no_more_offered']
                and 'incomplete' in app_card.status.text().casefold()
                and 'incomplete' in app_card.progress.format().casefold()
                and state.get('app_counts', {}).get('held') == 1
                and state.get('app_counts', {}).get('source_unverified') == 2,
                'A finished queue must preserve the incomplete search and two unverified source offers without claiming all apps are current.')
            self.check(prefix + '.held-app-finished.actual-driver-wait',
                'DRIVER' in progress.title.text() and 'driver' in cards['maintenance'].status.text().casefold()
                and 'Fixture.Network' in cards['maintenance'].details.text()
                and cards['driver_updates'].status.text() == 'Installing'
                and progress.progress.value() == 44 and not progress.completed,
                'Maintenance must identify the live driver installer while the skipped app stays finished and total maintenance remains incomplete.',
                evidence={'title': progress.title.text(), 'maintenance_status': cards['maintenance'].status.text(),
                    'maintenance_details': cards['maintenance'].details.text(),
                    'driver_status': cards['driver_updates'].status.text(), 'percentage': progress.progress.value()})
            self.buttons(progress, dimensions, prefix + '.held-app-finished', [progress.cancel_button])
            self.screenshot(progress, prefix + '-held-app-finished-driver-wait')
        finally:
            progress.completed = True
            progress.close()
            progress.deleteLater()
            drain(self.app)

    def review_update_wait(self, window, dimensions, prefix):
        """Replay the stale-stage regression without starting an updater."""
        cancel = threading.Event()
        progress = OptimizationProgressWindow(window, cancel)
        waiting = {'stage': 'Waiting for background application updates',
            'waiting_for': 'software_updates', 'percentage': 29,
            'description': ('Independent maintenance is complete. Application updates must finish '
                            'before conflicting maintenance and final verification.'),
            'processes': ['In-memory application update fixture: Fixture.App'],
            'jobs': [{'id': 'software_updates', 'status': 'waiting',
                'description': 'Updating approved package 2/7: Fixture.App (1.0 to 1.1)',
                'current': 1, 'total': 7, 'elapsed_seconds': 125},
                {'id': 'driver_updates', 'status': 'pending',
                 'description': 'Approved driver updates are queued behind app updates.',
                 'current': 0, 'total': 2, 'elapsed_seconds': 0}]}
        try:
            discovery = {'stage': 'Inspect current resource usage', 'maintenance_status': 'scanning',
                'description': 'Maintenance and both update workers have begun their independent discovery.', 'percentage': 8,
                'processes': ['In-memory maintenance discovery', 'In-memory application update scan', 'In-memory driver update scan'],
                'jobs': [{'id': 'software_updates', 'status': 'scanning', 'description': 'Read available application updates',
                          'current': 0, 'total': 0, 'elapsed_seconds': 3},
                         {'id': 'driver_updates', 'status': 'scanning', 'description': 'Read available driver updates',
                          'current': 0, 'total': 0, 'elapsed_seconds': 4}]}
            progress.update_progress(discovery)
            self.viewport(progress, dimensions, prefix + '.updates-concurrent')
            self.buttons(progress, dimensions, prefix + '.updates-concurrent', [progress.cancel_button])
            self.check(prefix + '.updates-concurrent.discovery',
                all(progress.worker_cards[identity].status.text() == 'Scanning'
                    and progress.worker_cards[identity].isVisible()
                    for identity in CORE_WORKERS[:3]) and progress.progress.value() == 8
                and progress.worker_cards['security_scan']._raw_status == 'not_selected'
                and progress.worker_cards['security_scan'].isVisible()
                and 'application update scan' in progress.processes.toPlainText()
                and 'driver update scan' in progress.processes.toPlainText(),
                'Maintenance and both updater cards must show concurrent discovery; the disabled scan stays visible without claiming an active scan.')
            self.screenshot(progress, prefix + '-concurrent-workers')
            maintenance_gate = dict(discovery, maintenance_status='waiting_for_preparation',
                maintenance_wait_reason='Waiting for driver preparation before temporary cleanup.',
                jobs=[{'id': 'software_updates', 'status': 'waiting_for_maintenance',
                       'description': 'Application update scope is prepared.', 'wait_reason': 'Temporary cleanup must finish first.',
                       'current': 0, 'total': 2, 'elapsed_seconds': 5},
                      {'id': 'driver_updates', 'status': 'preparing', 'description': 'Validate the approved driver scope.',
                       'current': 0, 'total': 1, 'elapsed_seconds': 5}])
            progress.update_progress(maintenance_gate)
            cards = progress.worker_cards
            self.check(prefix + '.updates-concurrent.maintenance-gate',
                cards['maintenance'].status.text() == 'Waiting for update preparation'
                and 'driver preparation' in cards['maintenance'].details.text()
                and cards['software_updates'].status.text() == 'Waiting for maintenance'
                and 'Temporary cleanup must finish first.' in cards['software_updates'].details.text()
                and cards['software_updates'].progress.value() == 0
                and cards['driver_updates'].status.text() == 'Preparing',
                'Prepared workers must name the maintenance dependency and preserve their real item counters while blocked.')
            installer_gate = dict(discovery, stage='Review installed applications', maintenance_status='running',
                jobs=[{'id': 'software_updates', 'status': 'installing', 'description': 'Install approved Fixture.App',
                       'current': 0, 'total': 2, 'elapsed_seconds': 7},
                      {'id': 'driver_updates', 'status': 'waiting_for_installer', 'description': 'Driver preparation is complete.',
                       'wait_reason': 'The application installer owns the mutation lane.',
                       'current': 0, 'total': 1, 'elapsed_seconds': 7}])
            progress.update_progress(installer_gate)
            self.check(prefix + '.updates-concurrent.installer-gate',
                cards['maintenance'].status.text() == 'Running'
                and cards['software_updates'].status.text() == 'Installing'
                and cards['driver_updates'].status.text() == 'Waiting for installer'
                and 'application installer owns' in cards['driver_updates'].details.text(),
                'A blocked driver worker must not claim Running or Installing while another installer owns the lane.')
            journal = r'D:\FixtureUser\Optimus\Data\parallel-updates\aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.json'
            unresolved = ('A previous update installer has an unresolved outcome; no automatic retry was started. '
                'Review installer state and the saved record before continuing: ' + journal)
            progress.update_progress({'stage': 'Apply saved privacy controls', 'percentage': 40,
                'description': 'The maintenance worker continues applying the saved privacy controls.',
                'jobs': [{'id': identity, 'status': 'deferred', 'description': unresolved,
                          'current': 0, 'total': 0, 'elapsed_seconds': 0}
                         for identity in ('software_updates', 'driver_updates')]})
            self.viewport(progress, dimensions, prefix + '.updates-deferred')
            self.buttons(progress, dimensions, prefix + '.updates-deferred', [progress.cancel_button])
            self.check(prefix + '.updates-deferred.compact-reason',
                all(installer_warning_caption_fits(cards[identity], progress, self.app)
                    and cards[identity].details.toolTip() == unresolved
                    and cards[identity].details.accessibleDescription() == unresolved
                    for identity in ('software_updates', 'driver_updates'))
                and progress.background_status.text().count(journal) == 1
                and journal not in progress.background_status.visible_text
                and progress.log.toPlainText().count(unresolved) == 1,
                'Shared unresolved-installer warnings must have short readable captions and preserve one full saved-record reason in the log.')
            deferred_geometry = measure_dashboard(progress)
            self.check(prefix + '.updates-deferred.layout',
                deferred_geometry['essentials'] and deferred_geometry['no_internal_overlap']
                and all(worker_reason_fits(card, progress, self.app) and card.elapsed.isHidden() for card in cards.values())
                and unresolved in progress.worker_details.toPlainText(),
                'Brief reasons may use spare space without clipping or overlap; elapsed details and complete reasons remain available without obscuring essential fields.')
            self.check(prefix + '.updates-deferred.honest-state',
                all(cards[identity].status.text() == 'Deferred' and cards[identity].progress.value() == 0
                    for identity in ('software_updates', 'driver_updates'))
                and cards['maintenance'].status.text() == 'Running' and progress.progress.value() == 40,
                'A deferred updater must not claim Installing or block the independently running maintenance worker.')
            self.screenshot(progress, prefix + '-deferred-update-details')
            progress.update_progress({'stage': 'Apply saved privacy controls', 'percentage': 29,
                'description': 'One or more selected operations or scan checks failed.',
                'log': 'FAILED: Apply saved privacy controls: fixture result requires review.'})
            progress.update_progress(waiting)
            self.viewport(progress, dimensions, prefix + '.updates-waiting')
            self.buttons(progress, dimensions, prefix + '.updates-waiting', [progress.cancel_button])
            self.check(prefix + '.updates-waiting.explicit-state',
                progress.title.text() == 'WAITING FOR APPLICATION UPDATES'
                and progress.stage.text() == waiting['stage']
                and 'privacy' not in progress.description.text().casefold(),
                'Waiting for an updater must replace the previous failed privacy stage and its active description.',
                evidence={'title': progress.title.text(), 'stage': progress.stage.text(),
                          'description': progress.description.text()})
            job_text = progress.background_status.text()
            self.check(prefix + '.updates-waiting.current-worker',
                not progress.background_status.isHidden() and 'Fixture.App' in job_text
                and '2/7' in job_text and '1/7 packages processed' in job_text
                and 'elapsed 2m 05s' in job_text
                and 'Fixture.App' in progress.processes.toPlainText(),
                'The waiting view must identify the current application, processed count and observed elapsed time.',
                evidence={'background': job_text, 'processes': progress.processes.toPlainText()})
            self.check(prefix + '.updates-waiting.progress-honesty',
                progress.progress.value() == 29 and progress.progress.value() < 100 and not progress.completed,
                'Waiting must retain completed-stage progress and must not claim full completion.',
                evidence={'percentage': progress.progress.value(), 'completed': progress.completed})
            self.check(prefix + '.updates-waiting.cancel-available',
                progress.cancel_button.isEnabled() and 'Cancel' in progress.cancel_button.text(),
                'An updater wait must keep cancellation available until the current update returns.')
            self.check(prefix + '.updates-waiting.failure-history',
                'FAILED: Apply saved privacy controls' in progress.log.toPlainText(),
                'Replacing a completed stage caption must preserve its failure evidence in the stage log.')
            cards = progress.worker_cards
            self.check(prefix + '.updates-waiting.three-worker-cards',
                [cards[key].heading.text() for key in CORE_WORKERS]
                    == ['Maintenance', 'App updates', 'Driver updates', 'Virus & malware scan']
                and measure_dashboard(progress)['all_visible']
                and cards['software_updates'].status.text().startswith('Running')
                and cards['driver_updates'].status.text() == 'Queued',
                'The maintenance/update panels and pinned scan card must stay visible and distinguish the running app installer from queued drivers.')
            self.screenshot(progress, prefix + '-updates-waiting')
            driver_wait = dict(waiting, stage='Waiting for background updates', waiting_for='installer_updates',
                active_job_id='driver_updates', next_stage='Check Windows security updates', percentage=57,
                description='The driver worker is still running. Conflicting maintenance and final verification wait for the update queue.',
                processes=['In-memory driver update fixture: Fixture GPU driver'],
                jobs=[{'id': 'software_updates', 'status': 'completed', 'description': 'Approved application updates returned.',
                       'current': 7, 'total': 7, 'elapsed_seconds': 145},
                      {'id': 'driver_updates', 'status': 'running', 'description': 'Installing approved Fixture GPU driver',
                       'current_package': 'Fixture GPU driver', 'current': 0, 'total': 2, 'elapsed_seconds': 12}])
            progress.update_progress(driver_wait)
            drain(self.app)
            self.check(prefix + '.updates-waiting.driver-handoff',
                progress.title.text() == 'WAITING FOR BACKGROUND UPDATES'
                and cards['maintenance'].status.text() == 'Waiting for update lane'
                and cards['software_updates'].status.text() == 'Completed'
                and cards['driver_updates'].status.text() == 'Running'
                and 'Fixture GPU driver' in cards['driver_updates'].details.text()
                and cards['driver_updates'].elapsed.text() == 'Elapsed: 12s'
                and cards['driver_updates'].progress.value() == 0
                and cards['driver_updates'].progress.maximum() == 2,
                'The same window must show application completion and the current driver installer without claiming simultaneous installers.')
            self.screenshot(progress, prefix + '-driver-updates-waiting')
            progress.cancel_button.click()
            progress.update_progress(driver_wait)
            self.check(prefix + '.updates-waiting.cancellation-stable',
                cancel.is_set() and not progress.cancel_button.isEnabled()
                and 'Cancellation requested.' in progress.description.text(),
                'Cancellation must remain visible when the updater sends a later heartbeat.')
            progress.update_progress({'stage': 'Verify maintenance outcomes', 'percentage': 85,
                'description': 'Fixture updater returned. No operating-system changes were performed.', 'jobs': []})
            self.check(prefix + '.updates-waiting.foreground-resumes',
                progress.title.text() == 'OPTIMIZATION IN PROGRESS'
                and progress.stage.text() == 'Verify maintenance outcomes'
                and progress.background_status.isHidden(),
                'A later foreground stage must replace the waiting title and remove the finished background display.')
        finally:
            progress.completed = True
            progress.spinner.stop()
            progress.close()
            progress.deleteLater()
            drain(self.app)

    def review_workflow(self, window, backend, dimensions, prefix):
        entered, release = threading.Event(), threading.Event()
        entered_batch, release_batch = threading.Event(), threading.Event()

        def optimize(settings, progress_callback, cancel_event, **unused):
            entered.set()
            progress_callback({'stage': 'Fixture inspection', 'percentage': 30,
                'description': 'No operating-system operation is being performed.', 'processes': ['In-memory fixture worker']})
            if not release.wait(10):
                raise RuntimeError('Fixture initial release timed out.')
            return workflow_report()

        def apply(parent, settings, *, progress_callback, cancel_event):
            entered_batch.set()
            progress_callback({'stage': 'Fixture correction review', 'percentage': 50,
                'description': 'The fixture correction is deferred; no host changes.', 'processes': ['In-memory fixture worker']})
            if not release_batch.wait(10):
                raise RuntimeError('Fixture follow-up release timed out.')
            return workflow_report('c' * 32, parent_run_id=parent['id'], status='completed_with_errors',
                counts={'completed': 0, 'deferred': 1}, summary='0 action/check completed; 1 deferred.')

        backend.optimize.side_effect, backend.apply_available_fixes.side_effect = optimize, apply
        # Real workflow dispatch needs smoke_test=False, while every backend
        # operation remains an in-memory fixture. Keep its optional live sampler
        # inert as well; this review supplies observations explicitly elsewhere.
        sampler_patch = patch('optimus.live_metrics.LiveMetrics.start', return_value=False)
        inert_sampler_start = sampler_patch.start()
        previous_smoke_test = window.smoke_test
        window.smoke_test = False
        window._offer_post_optimization_reviews = Mock()
        try:
            window.main_buttons[0].click()
            drain(self.app, entered.is_set)
            progress = window._progress_window
            self.viewport(progress, dimensions, prefix + '.progress-active')
            self.buttons(progress, dimensions, prefix + '.progress-active', [progress.cancel_button])
            window.start_optimization()
            self.check(prefix + '.workflow.single-initial-worker', backend.optimize.call_count == 1
                and window.busy and not window.main_buttons[0].isEnabled(),
                'A repeated Optimize request must not launch a second active workflow.')
            release.set()
            drain(self.app, lambda: not window.busy)
            self.viewport(progress, dimensions, prefix + '.progress-results')
            self.buttons(progress, dimensions, prefix + '.progress-results',
                [progress.auto_continue_button, progress.cancel_button])
            self.check(prefix + '.workflow.explicit-auto-continue', progress.auto_continue_button.isEnabled()
                and not progress.auto_continue_button.isDefault() and not progress.auto_continue_button.autoDefault()
                and backend.apply_available_fixes.call_count == 0,
                'Auto continue must be available after completed results and require an explicit click.')
            self.check(prefix + '.workflow.unverified-honesty', 'Not fully verified' in progress.verification_summary.text()
                and '0 confirmed' in progress.verification_summary.text(),
                'An unverified fixture outcome must not display a verified-success summary.')
            scope_controls = (progress.verification_summary,
                progress.auto_continue_summary, progress.auto_continue_details)
            if progress.verification_findings.text():
                scope_controls += (progress.verification_findings,)
            scope_geometry = []
            for control in scope_controls:
                reveal_control(control, progress, self.app)
                scope_geometry.append(control_geometry(control, progress))
            self.check(prefix + '.workflow.visible-completion-scope',
                all(item['reachable'] for item in scope_geometry)
                and progress.verification_details.isReadOnly() and progress.auto_continue_details.isReadOnly()
                and control_geometry(progress.auto_continue_button, progress, hit_test=True)['reachable'],
                'The plain verification summary and exact automatic-action scope must be reachable before pressing the fixed Auto continue button.',
                evidence=scope_geometry)
            self.check(prefix + '.workflow.scope-outside-details', not progress.details_toggle.isChecked()
                and all(not progress.content_scroll.isAncestorOf(control) for control in scope_controls)
                and progress.content_scroll.isAncestorOf(progress.verification_details)
                and not progress.verification_details.isVisibleTo(progress),
                'The plain completion summary and approval scope stay visible; raw verification evidence is behind Details.')
            self.screenshot(progress, prefix + '-completed-results')
            progress.auto_continue_button.click()
            drain(self.app, entered_batch.is_set)
            progress.autoContinueRequested.emit()
            window.start_optimization()
            self.check(prefix + '.workflow.single-follow-up-worker', backend.apply_available_fixes.call_count == 1
                and backend.optimize.call_count == 1 and window.busy,
                'Auto continue reentrancy must not repeat the batch or the original cleanup.')
            release_batch.set()
            drain(self.app, lambda: not window.busy)
            self.viewport(progress, dimensions, prefix + '.follow-up-results')
            self.buttons(progress, dimensions, prefix + '.follow-up-results', [progress.cancel_button])
            self.check(prefix + '.workflow.follow-up-deferred', '1 deferred' in progress.auto_continue_summary.text()
                and 'Not fully verified' in progress.verification_summary.text()
                and progress.auto_continue_button.isHidden(),
                'Deferred follow-up work must remain visible and the consumed batch must not rearm itself.')
            self.screenshot(progress, prefix + '-follow-up-results')
            progress.autoContinueRequested.emit()
            self.check(prefix + '.workflow.stale-request', backend.apply_available_fixes.call_count == 1,
                'A stale completed-result signal must not repeat applied or deferred work.')
            progress.cancel_button.click()
            drain(self.app, lambda: window._offer_post_optimization_reviews.called)
            self.check(prefix + '.workflow.manual-continue', window._offer_post_optimization_reviews.call_count == 1,
                'Manual recommendations must open only once after explicit Continue.')
            sampler = progress._live_metrics_service
            self.check(prefix + '.workflow.no-live-sampler', inert_sampler_start.called
                and sampler is not None and sampler._thread is None,
                'The in-memory workflow uses an inert metrics start and creates no machine-sampling thread.',
                evidence={'inert_start_calls': inert_sampler_start.call_count,
                    'sampler_thread_created': sampler is not None and sampler._thread is not None})
        finally:
            try:
                release.set()
                release_batch.set()
                window.pool.waitForDone(5000)
                drain(self.app)
            finally:
                window.smoke_test = previous_smoke_test
                sampler_patch.stop()

    def review_startup_update(self, window, backend, dimensions, prefix):
        """Offline prompt/progress views; no checker, download or Backend runs."""
        saved = backend.preferences()
        saved.update(setup_version=CURRENT_SETUP_VERSION, cleanup_enabled=True,
            m365_debloat_enabled=True, consumer_debloat_enabled=True,
            consumer_debloat_package_names=['Microsoft.Copilot'], browser_cookies_enabled=True,
            browser_cleanup_browsers=['chrome'], browser_keep_domains=['example.com'])
        original = backend.preferences()
        dialog = make_startup_update_dialog(window, {'version': '999999.999999.999999'}, saved)
        try:
            self.viewport(dialog, dimensions, prefix + '.startup-update')
            controls = dialog.update_buttons
            self.buttons(dialog, dimensions, prefix + '.startup-update', list(controls.values()))
            self.check(prefix + '.startup-update.explicit-choices',
                controls['yes'].text().startswith('Yes') and controls['no'].text().startswith('No')
                and controls['adjust'].isDefault() and not controls['yes'].autoDefault()
                and dialog.update_choice is None,
                'A startup update must offer labeled Yes/No/Adjust, default to Adjust and approve nothing on display.')
            shown = dialog.saved_actions.toPlainText()
            self.check(prefix + '.startup-update.actual-warning', dialog.saved_actions.isReadOnly()
                and 'Microsoft 365 hub/companion' in shown and 'Microsoft.Copilot' in shown
                and 'sign you out' in shown and 'example.com' in shown
                and dialog.saved_actions.height() > 80,
                'Update-then-clean approval must contain the real scrollable saved removal/browser warning.')
            self.screenshot(dialog, prefix + '-startup-update-prompt')
            controls['no'].click()
            self.check(prefix + '.startup-update.no-implicit-actions', dialog.update_choice == 'no_update'
                and backend.preferences() == original and not backend.optimize.called
                and not backend.analysis_start.called,
                'Choosing No in the update prompt must not save settings, start maintenance or collect data.')
        finally:
            dialog.close()
            dialog.deleteLater()
            drain(self.app)
        cancel = threading.Event()
        progress = SelfUpdateProgressWindow(window, cancel)
        try:
            progress.update_phase({'phase': 'Download release', 'description':
                'Fixture bytes only. Auto Clean has not started; no network or host change is performed.',
                'bytes_received': 25, 'bytes_total': 100})
            self.viewport(progress, dimensions, prefix + '.startup-update-progress')
            self.buttons(progress, dimensions, prefix + '.startup-update-progress', [progress.cancel_button])
            self.check(prefix + '.startup-update.download-honesty', progress.progress.value() == 25
                and '25%' in progress.spinner._label.text()
                and progress.worker_grid.isHidden() and progress.live_system_status.isHidden()
                and 'UPDATING OPTIMUS' in progress.title.text() and not progress.auto_continue_button.isVisible()
                and 'Auto Clean has not started' in progress.description.text(),
                'Self-update progress must report its own bytes without inventing maintenance workers or completion.')
            self.screenshot(progress, prefix + '-startup-update-progress')
            progress.cancel_button.click()
            self.check(prefix + '.startup-update.cooperative-cancel', cancel.is_set()
                and not progress.completed and not backend.optimize.called,
                'Update cancellation must signal the owned job and must not approve cleanup or fabricate completion.')
        finally:
            progress.completed = True
            progress.spinner.stop()
            progress.loading_animation.stop()
            progress.close()
            progress.deleteLater()
            drain(self.app)

    def review_transfer_comparison_and_scan(self, window, dimensions, prefix):
        from optimus.worker_totals import WorkerResourceTotals
        progress = OptimizationProgressWindow(window, threading.Event())
        try:
            self.viewport(progress, dimensions, prefix + '.resource-comparison')
            progress.configure_workers({'spyware_scan_enabled': True})
            removed = WorkerResourceTotals()
            removed.removal_receipt('cleanup:fixture-comparison', {'deleted_bytes': 314572800, 'deleted_count': 137})
            downloaded = WorkerResourceTotals('software_updates')
            downloaded.observe({'item_progress': {'key': 'software:update:Fixture.App', 'phase': 'download',
                'downloaded_bytes': 104857600, 'download_total_bytes': 104857600,
                'bytes_source': 'winget_native', 'bytes_estimated': True}})
            event = {'stage': 'Scan for spyware and malware', 'percentage': 74,
                'description': 'Virus, malware and spyware scan; in-memory fixture only.',
                'scan_status': 'scanning', 'scan_elapsed_seconds': 23,
                'resource_totals': removed.snapshot(),
                'item_progress': {'key': 'security:defender:quick_scan', 'label': 'Defender quick scan',
                    'phase': 'scan', 'percent': None},
                'jobs': [{'id': 'software_updates', 'status': 'completed', 'current': 1, 'total': 1,
                    'resource_totals': downloaded.snapshot()}]}
            progress.update_progress(event)
            progress.update_progress(copy.deepcopy(event))
            drain(self.app)
            comparison = progress.resource_comparison
            card = progress.worker_cards['security_scan']
            self.check(prefix + '.resource-comparison.measured-shares',
                comparison.snapshot['removed_percent'] == 75
                and comparison.snapshot['downloaded_percent'] == 25
                and comparison.snapshot['removed_files'] == 137
                and '75.0%' in comparison.removed.text() and '25.0%' in comparison.downloaded.text(),
                'Repeated snapshots must show one measured cleanup/download ratio, not sum repeated ticks or imply installed footprint.')
            self.check(prefix + '.resource-comparison.placement-and-fit',
                window_rect(progress.progress, progress).bottom() < window_rect(comparison, progress).top()
                and window_rect(comparison, progress).bottom() < window_rect(progress.worker_grid, progress).top()
                and progress.body_scroll.horizontalScrollBar().maximum() == 0
                and window_rect(comparison.removed, comparison).right()
                    < window_rect(comparison.downloaded, comparison).left()
                and progress.rect().contains(window_rect(comparison, progress)),
                'The two labelled byte shares must fit below overall progress without horizontal overflow.')
            self.check(prefix + '.antimalware.unknown-is-indeterminate',
                card.activity_ring.value_percent is None and card.activity_ring.active
                and card.progress.text() == 'Percentage unavailable'
                and card.completion.text() == 'Overall: —' and card.elapsed.text() == 'Elapsed: 23s',
                'An opaque Defender scan must show live elapsed time, not a time-derived or maintenance-stage percentage.')
            self.screenshot(progress, prefix + '-resource-comparison')
            progress.update_progress(dict(event, scan_status='completed', completion_verified=True,
                active_threat_count=1, scan_elapsed_seconds=25))
            drain(self.app)
            self.check(prefix + '.antimalware.completed-needs-review',
                card.activity_ring.value_text() == '100%' and card._raw_status == 'needs_review'
                and 'Active threats: 1' in card.totals.text(),
                'Verified scan completion with an active threat must keep 100% scan progress and request review, not claim a clean machine.')
            reveal_control(card, progress, self.app)
            drain(self.app)
            self.screenshot(progress, prefix + '-antimalware-review')
            progress.configure_workers({})
            self.check(prefix + '.resource-comparison.reset',
                not comparison.snapshot['removed_known'] and not comparison.snapshot['downloaded_known']
                and comparison.snapshot['removed_percent'] is None,
                'A fresh run clears byte totals; missing sizes do not become a fabricated 100% share.')
        finally:
            progress.completed = True
            progress._worker_elapsed_timer.stop()
            progress.close()
            progress.deleteLater()
            drain(self.app)

    def review_dashboard(self, window, backend, dimensions, prefix):
        """Normal dashboard fits; larger text can reach each control by real scroll."""
        progress = OptimizationProgressWindow(window, threading.Event())
        try:
            progress.configure_workers({'software_updates_enabled': True,
                'driver_updates_enabled': True, 'spyware_scan_enabled': True})
            progress.update_progress({'stage': 'Clean temporary files', 'percentage': 44,
                'description': 'A long fixture-only cleanup detail. ' * 20,
                'resource_totals': {'removed_known': True, 'removed_bytes': 314572800, 'removed_files': 137},
                'item_progress': {'key': 'fixture:cleanup', 'label': 'Checked approved files',
                    'phase': 'cleanup', 'percent': 62},
                'jobs': [{'id': 'software_updates', 'status': 'installing', 'current': 1, 'total': 3,
                    'description': 'A long approved fixture application update. ' * 20,
                    'item_progress': {'key': 'fixture:app', 'label': 'Fixture.App', 'phase': 'download', 'percent': 81}},
                    {'id': 'driver_updates', 'status': 'waiting_for_installer', 'current': 0, 'total': 2,
                     'description': 'Waiting for the approved fixture installer.'}]})
            for card in progress.worker_cards.values():
                card.set_navigation({'session_id': 'f' * 32, 'revision': 1,
                    'can_back': True, 'can_next': True, 'can_cancel': True,
                    'message': 'Navigation detail must not expand the pinned cards. ' * 15})
            for pixels in (None, 25):
                label = 'standard' if pixels is None else 'font25'
                if pixels is not None:
                    progress.setStyleSheet(window.styleSheet() + '\nQFrame#WorkflowWorkerCard QLabel, '
                        f'QFrame#WorkflowWorkerCard QProgressBar {{font-size:{pixels}px;}}')
                self.viewport(progress, dimensions, prefix + '.dashboard.' + label)
                measured = measure_dashboard(progress)
                names = ('all_reachable', 'body_scroll', 'essentials', 'labels', 'navigation_hitboxes',
                         'equal_cards', 'no_overlap', 'no_internal_overlap', 'two_by_two', 'footer_clear',
                         'no_horizontal_scroll') + (('all_visible',) if pixels is None else ())
                for name in names:
                    self.check(prefix + '.dashboard.' + label + '.' + name.replace('_', '-'), measured[name],
                        'Four equal core cards retain readable labels and actual ancestor/hit-test reachability; normal text fits while enlarged content may scroll vertically.',
                        evidence=measured)
                self.screenshot(progress, prefix + '-dashboard-' + label)
            self.review_analysis_panel(progress, dimensions, prefix)
            self.review_fullscreen(progress, dimensions, prefix + '.progress')
            self.check(prefix + '.dashboard.fixture-only', progress._live_metrics_service is None
                and not backend.optimize.called and not backend.apply_available_fixes.called,
                'Dashboard resize and font fixtures must start no host operations or live sampler.')
        finally:
            progress.completed = True
            progress._worker_elapsed_timer.stop()
            progress.close()
            progress.deleteLater()
            drain(self.app)

    def review_fullscreen_router(self):
        measured = measure_fullscreen_routing(self.app)
        samples = measured['samples']
        self.check('fullscreen-router.one-application-filter', all(row['one_application_router'] for row in samples),
            'All hidden windows share one application-owned fullscreen router.', evidence=measured)
        self.check('fullscreen-router.constant-unrelated-dispatch', all(
            not any(row['unrelated_callbacks']) and not any(row['ordinary_key_callbacks']) for row in samples),
            'Unrelated events and ordinary keys invoke zero per-window handlers at 1/16/64 retained hidden windows; callback counts, not timing, establish constant dispatch.',
            evidence=measured)
        self.check('fullscreen-router.targeted-keys', all(
            row['routed_key_callbacks'] == [1] + [0] * (row['hidden_windows'] - 1) for row in samples),
            'A fullscreen shortcut override reaches exactly the handler for its own window.', evidence=measured)
        self.check('fullscreen-router.weak-lifetime', all(
            row['retained_wrappers_after_destruction_and_gc'] == 0 for row in samples),
            'Destroying fixture windows and collecting them leaves no window/control Python wrappers retained by routing.',
            evidence=measured)
        self.check('fullscreen-router.fixture-only', measured['fixture_windows_only']
            and measured['timing_thresholds_used'] is False,
            'Routing checks use inert QWidget instances and actual Qt events; no backend, machine benchmark or maintenance runs.')

    def review_fullscreen(self, window, dimensions, prefix):
        """Use actual UI events on an inert window; Escape must never cancel work."""
        button = window.fullscreen.button
        measured = measure_button(button, window, dimensions, self.app)
        self.check(prefix + '.fullscreen.controls', measured['status'] == 'passed'
            and button.accessibleName() and 'F11' in button.toolTip(),
            'Full screen must be a labelled, reachable control with keyboard help.', evidence=measured)
        before = QRect(window.geometry())
        cancel = getattr(window, 'cancel', getattr(window, '_cancel', None))
        was_cancelled = cancel.is_set() if cancel is not None else None
        def key(value):
            target = getattr(window, 'editor', button)
            for kind in (QEvent.KeyPress, QEvent.KeyRelease):
                self.app.sendEvent(target, QKeyEvent(kind, value, Qt.NoModifier))
            drain(self.app)
        button.click()
        drain(self.app)
        entered_button = window.isFullScreen() and button.isChecked()
        if prefix.endswith('.progress'):
            self.screenshot(window, prefix.replace('.', '-') + '-fullscreen')
        key(Qt.Key_Escape)
        restored_escape = not window.isFullScreen() and window.geometry() == before
        key(Qt.Key_F11)
        entered_keyboard = window.isFullScreen()
        key(Qt.Key_F11)
        restored_keyboard = not window.isFullScreen() and window.geometry() == before
        self.check(prefix + '.fullscreen.keyboard-restore', entered_button and entered_keyboard
            and restored_escape and restored_keyboard,
            'Button/F11 enter full screen; Esc/F11 restore the previous real geometry, including editor focus.',
            evidence={'before': _rect(before), 'after': _rect(window.geometry()),
                'button_entered': entered_button, 'keyboard_entered': entered_keyboard})
        self.check(prefix + '.fullscreen.no-cancel', window.isVisible()
            and (cancel is None or cancel.is_set() == was_cancelled),
            'Entering and leaving full screen must neither dismiss the window nor cancel its inert worker.')

    def review_analysis_panel(self, progress, dimensions, prefix):
        """Bottom information stays outside Details; only passive fixture data is used."""
        progress.setStyleSheet(progress.owner.styleSheet())
        progress.details_toggle.setChecked(False)
        self.viewport(progress, dimensions, prefix + '.analysis')
        guard = progress.space_guard_status
        self.check(prefix + '.analysis.initial-unknown', 'unknown' in guard.text().casefold()
            and 'awaiting' in guard.text().casefold(),
            'An unmeasured buffer must explicitly await verification, not claim every drive passed.')
        progress.live_system_status.update_metrics({
            'computer': {'cpu_percent': 73.5, 'memory_percent': 42., 'cpu_frequency_mhz': 3200},
            'network': {'kind': 'wifi', 'adapter': 'Fixture radio', 'receive_mbps': 8.,
                'send_mbps': 1., 'link_mbps': 866., 'is_up': True, 'internet_state': 'unverified'}})
        payload = {'enabled': True, 'complete': True, 'target_bytes': 2147483648,
            'volumes': [{'name': 'C:', 'free_bytes': 3221225472, 'target_bytes': 2147483648,
                'shortfall_bytes': 0, 'below_target': False},
                {'name': 'D:', 'free_bytes': 1073741824, 'target_bytes': 2147483648,
                'shortfall_bytes': 1073741824, 'below_target': True}],
            'warnings': ['Fixture drive D: below target.']}
        progress._update_space_guard(payload)
        progress.loading_animation.start()
        drain(self.app)
        self.check(prefix + '.analysis.measured-buffer',
            all(text in guard.text() for text in ('WARNING', 'C:', 'D:', 'free 3.00 GiB',
                'target 2.00 GiB', 'shortfall 1.00 GiB'))
            and progress.space_guard_icon.isVisibleTo(progress)
            and 'does not reserve' in guard.toolTip(),
            'Measured free/target/shortfall values and a real low-space warning remain distinct from reservation or deletion approval.')
        self.check(prefix + '.analysis.passive-metrics',
            all(text in progress.live_system_status.computer.text() for text in ('73.5%', '42.0%', '3.20 GHz'))
            and all(text in progress.live_system_status.network.text() for text in ('Wi-Fi', '8.00 Mbps', '866 Mbps', 'unverified')),
            'CPU/RAM and passive traffic remain utilization observations; Internet capacity stays unverified.')
        effective_summary = (progress.background_status if progress.background_status.isVisibleTo(progress)
                             else progress.description)
        visible = (progress.loading_animation, progress.live_system_status.computer,
            progress.live_system_status.network, effective_summary, guard)
        self.check(prefix + '.analysis.foreground-description-retained',
            progress.description.text() in progress.analysis_panel.toolTip()
            and progress.description.text() in progress.worker_details.toPlainText(),
            'If background status occupies the bounded summary, complete foreground detail remains in the analysis tooltip and transcript.')
        for label, size, pixels in (('standard', dimensions, None), ('font25', dimensions, 25),
                                    ('small', (640, 480), 25)):
            if pixels is not None:
                progress.setStyleSheet(progress.owner.styleSheet() + '\nQFrame#WorkflowWorkerCard QLabel, '
                    f'QFrame#WorkflowWorkerCard QProgressBar {{font-size:{pixels}px;}}')
            self.viewport(progress, size, prefix + '.analysis.' + label)
            controls = []
            for control in visible:
                reveal_control(control, progress, self.app)
                controls.append(control_geometry(control, progress))
            dashboard = measure_dashboard(progress, self.app)
            self.check(prefix + '.analysis.' + label + '.reachable',
                all(item['reachable'] for item in controls) and dashboard['all_reachable']
                and dashboard['footer_clear'] and dashboard['no_horizontal_scroll']
                and not progress.details_toggle.isChecked(),
                'Gag, computer/network, buffer values and every worker control must be reachable through actual ancestors while Details stays closed.',
                evidence={'controls': controls, 'dashboard': dashboard})
            if label == 'standard':
                progress.body_scroll.verticalScrollBar().setValue(0)
                drain(self.app)
                self.check(prefix + '.analysis.standard.no-scroll-fit',
                    progress.body_scroll.verticalScrollBar().maximum() == 0
                    and all(control_geometry(control, progress)['reachable'] for control in visible),
                    'Normal requested viewports fit the four core cards and bounded bottom information together.')
            reveal_control(progress.analysis_panel, progress, self.app)
            self.screenshot(progress, prefix + '-analysis-' + label)
        progress.setStyleSheet(progress.owner.styleSheet())
        self.viewport(progress, dimensions, prefix + '.analysis.details')
        multi = copy.deepcopy(payload)
        multi['volumes'].append({'name': 'F:', 'free_bytes': 53687091200, 'target_bytes': 2147483648,
            'shortfall_bytes': 0, 'below_target': False})
        progress._update_space_guard(multi)
        reveal_control(guard, progress, self.app)
        drain(self.app)
        painted_guard = getattr(guard, 'visible_text', guard.text())
        self.check(prefix + '.analysis.multi-volume-complete',
            all(text in painted_guard for text in ('C:', 'D:', 'F:', 'free 50.00 GiB',
                'target 2.00 GiB', 'shortfall 1.00 GiB'))
            and guard.height() >= guard.heightForWidth(guard.width())
            and control_geometry(guard, progress)['reachable']
            and not progress.details_toggle.isChecked()
            and progress.body_scroll.horizontalScrollBar().maximum() == 0,
            'Every C/D/F buffer row must paint its values and remain reachable; a three-line summary cannot silently hide a drive.',
            evidence={'text': guard.text(), 'painted_text': painted_guard,
                'required_height': guard.heightForWidth(guard.width()), 'actual_height': guard.height()})
        self.screenshot(progress, prefix + '-analysis-multivolume')
        progress.details_toggle.setChecked(True)
        drain(self.app)
        content = progress.content_scroll.widget()
        self.check(prefix + '.analysis.details-only-logs', content.isAncestorOf(progress.processes)
            and content.isAncestorOf(progress.log)
            and content.isAncestorOf(progress.verification_details)
            and progress.verification_details.isHidden()
            and set(content.findChildren(QPlainTextEdit)) == {
                progress.processes, progress.log, progress.verification_details}
            and all(not content.isAncestorOf(control) and control.isVisibleTo(progress)
                for control in (progress.analysis_panel, progress.worker_grid, progress.space_guard_status))
            and progress.content_scroll.isVisibleTo(progress),
            'During analysis Details shows processes and logs; technical verification stays hidden until results. Dashboard and bottom information stay in the body.')
        progress.details_toggle.setChecked(False)
        drain(self.app)
        self.check(prefix + '.analysis.details-close-preserves-info', progress.content_scroll.isHidden()
            and progress.analysis_panel.isVisibleTo(progress) and progress.worker_grid.isVisibleTo(progress),
            'Closing Details must hide process/log content without hiding bottom information or workers.')
        movie = progress.loading_animation._movie
        self.check(prefix + '.analysis.gag-decode', progress.loading_animation.ready
            and movie is not None and movie.isValid() and movie.jumpToFrame(0)
            and not movie.currentImage().isNull(),
            'The bundled gag must decode an actual QMovie frame locally; a label or placeholder cannot establish animation readiness.')
        ran = paused = resumed = stopped = False
        if movie is not None and movie.isValid():
            # Permit animation for this disposable widget only. No OS motion
            # preference or real application's configuration is changed.
            with patch('optimus.widgets.local_loading.motion_allowed', return_value=True):
                progress.loading_animation.start()
                deadline = time.monotonic() + 2
                while movie.currentFrameNumber() <= 0 and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(.005)
                ran = movie.state() == QMovie.Running and movie.currentFrameNumber() > 0
                progress.loading_animation.hide()
                drain(self.app)
                paused = movie.state() != QMovie.Running
                progress.loading_animation.start()
                drain(self.app)
                resumed = movie.state() == QMovie.Running
                progress.loading_animation.stop()
                stopped = movie.state() != QMovie.Running and progress.loading_animation.isHidden()
        progress.loading_animation.start()
        drain(self.app)
        poster = progress.loading_animation.pixmap()
        self.check(prefix + '.analysis.gag-lifecycle', ran and paused and resumed and stopped
            and progress.loading_animation.isVisibleTo(progress)
            and movie is not None and movie.state() != QMovie.Running
            and poster is not None and not poster.isNull(),
            'A real frame advances when motion is permitted; hide pauses, show resumes, stop releases playback, and reduced motion retains a decoded static poster.')
        progress._update_space_guard({'enabled': True, 'complete': False, 'target_bytes': 2147483648,
            'volumes': [{'name': 'Unknown', 'free_bytes': None, 'shortfall_bytes': None}], 'warnings': []})
        self.check(prefix + '.analysis.incomplete-not-healthy', 'needs review' in guard.text()
            and 'unknown' in guard.text() and progress.space_guard_icon.isVisibleTo(progress),
            'Incomplete or missing drive counters must stay unknown and require review.')
        progress._update_space_guard({'enabled': False})
        self.check(prefix + '.analysis.disabled-not-healthy', 'disabled' in guard.text()
            and 'unverified' in guard.text() and not progress.space_guard_icon.isVisibleTo(progress),
            'Disabling the read-only guard cannot imply a measured healthy drive.')

    def review_sandbox(self, dimensions, prefix):
        """Render real Sandbox controls against a mock workspace only."""
        from optimus import sandbox
        root = self.output / 'fixture-project' / prefix
        workspace = SimpleNamespace(root=root, source_root=root,
            files=Mock(return_value=['src/optimus/ui.py']),
            read=Mock(return_value='# Disposable source fixture\nprint("Optimus fixture")\n'),
            save=Mock(), revert=Mock(), restore_original=Mock(), versions=Mock(return_value=[]),
            export=Mock(), validate_all=Mock(return_value=[]))
        backend = SimpleNamespace(data_dir=self.output / 'fixture-sandbox-state', source_root=Mock(return_value=root))
        forbidden = Mock(side_effect=AssertionError('Sandbox review must never spawn or restart a process.'))
        with patch.object(sandbox, 'SourceWorkspace', return_value=workspace) as factory, \
             patch.object(sandbox.subprocess, 'Popen', forbidden):
            editor = sandbox.SandboxWindow(backend)
            try:
                self.viewport(editor, dimensions, prefix + '.sandbox')
                buttons = editor.findChildren(QPushButton)
                self.buttons(editor, dimensions, prefix + '.sandbox', buttons)
                self.check(prefix + '.sandbox.editor-layout',
                    editor.splitter.isVisibleTo(editor) and editor.tree.isVisibleTo(editor)
                    and editor.editor.isVisibleTo(editor) and editor.editor.width() >= 180
                    and editor.rect().contains(window_rect(editor.splitter, editor))
                    and not window_rect(editor.tree, editor).intersects(window_rect(editor.editor, editor))
                    and editor.editor.toPlainText() == workspace.read.return_value,
                    'Sandbox source tree and editor must fit side by side in the requested window.')
                self.hover_descriptions(editor, buttons, prefix + '.sandbox')
                self.review_fullscreen(editor, dimensions, prefix + '.sandbox')
                self.screenshot(editor, prefix + '-sandbox')
                self.check(prefix + '.sandbox.fixture-only', factory.call_args.args == (root, backend.data_dir)
                    and not forbidden.called and not any(getattr(workspace, name).called
                        for name in ('save', 'revert', 'restore_original', 'export', 'validate_all')),
                    'Sandbox rendering uses a mock source workspace; it never writes real Sandbox data or restarts Optimus.')
            finally:
                editor.editor.document().setModified(False)
                editor.close()
                editor.deleteLater()
                drain(self.app)

    def hover_descriptions(self, window, controls, prefix):
        for index, button in enumerate(controls):
            # Exercise the real application event filter used on hover. Do not
            # synthesize a click or open a native tooltip window offscreen.
            self.app.sendEvent(button, QEvent(QEvent.Enter))
            self.check(prefix + f'.hover-description-{index}', bool(button.toolTip().strip())
                and bool(button.accessibleDescription().strip()),
                'Every action must expose a hover description and an accessible description.',
                evidence={'label': button.text(), 'tooltip': button.toolTip(),
                          'accessible_description': button.accessibleDescription()})

    def run(self):
        self.review_fullscreen_router()
        for dimensions in VIEWPORTS:
            prefix = f'{dimensions[0]}x{dimensions[1]}'
            backend = FixtureBackend(self.output / 'fixture-state' / prefix, self.system)
            window = None
            try:
                factory = OptimusWindow if self.system == 'win32' else NativeOptimusWindow
                window = factory(backend, smoke_test=True)
                self.viewport(window, dimensions, prefix + '.main')
                self.check(prefix + '.main.four-actions', len(window.main_buttons) == 4
                    and window.main_buttons[-1].text() == 'Revert',
                    'The home screen must offer Optimize, Settings, Sandbox and the requested Revert action.')
                self.buttons(window, dimensions, prefix + '.main', window.main_buttons)
                self.hover_descriptions(window, window.main_buttons, prefix + '.main')
                self.screenshot(window, prefix + '-main')
                self.review_fullscreen(window, dimensions, prefix + '.main')
                self.review_dashboard(window, backend, dimensions, prefix)
                self.review_sandbox(dimensions, prefix)
                self.review_launch(window, backend, dimensions, prefix)
                self.review_startup_update(window, backend, dimensions, prefix)
                self.review_setup(backend, dimensions, prefix)
                self.review_speed(window, backend, dimensions, prefix)
                self.review_optional_tools(window, backend, dimensions, prefix)
                self.review_toolkit(window, backend, dimensions, prefix)
                self.review_additional_workers(window, backend, dimensions, prefix)
                self.review_worker_controls_and_metrics(window, backend, dimensions, prefix)
                self.review_transfer_comparison_and_scan(window, dimensions, prefix)
                self.review_maintenance_progress(window, backend, dimensions, prefix)
                self.review_app_rules(backend, dimensions, prefix)
                self.review_revert(window, backend, dimensions, prefix)
                self.review_security_selection(window, dimensions, prefix)
                self.review_held_app_wait(window, dimensions, prefix)
                self.review_update_wait(window, dimensions, prefix)
                self.review_workflow(window, backend, dimensions, prefix)
                self.check(prefix + '.no-background-analysis', backend.analysis_start.call_count == 0,
                    'Fixture navigation must never resume background collection or automatic startup maintenance.')
            except Exception as error:
                self.check(prefix + '.scenario-exception', False,
                    'A fixture review could not finish: ' + type(error).__name__ + ': ' + str(error))
            finally:
                if window is not None:
                    self.dispose(window)
        question = make_yes_no_dialog(None, 'Fixture permission choice', 'Review this fixture action?')
        try:
            self.viewport(question, VIEWPORTS[0], 'confirmation')
            yes, no = question.button(QMessageBox.Yes), question.button(QMessageBox.No)
            self.buttons(question, VIEWPORTS[0], 'confirmation', [yes, no])
            self.check('confirmation.negative-default', question.defaultButton() is no
                and question.escapeButton() is no and yes.text().startswith('Yes') and no.text().startswith('No'),
                'Yes/No must be visibly labelled and No must remain the default and Escape action.')
        finally:
            question.close()
            question.deleteLater()
            drain(self.app)
        checks = self.report['checks']
        critical = sum(item['status'] == 'failed' and item['severity'] == 'critical' for item in checks)
        self.report['counts'] = {'passed': sum(item['status'] == 'passed' for item in checks),
            'failed': sum(item['status'] == 'failed' for item in checks), 'critical': critical,
            'manual_review_areas': len(MANUAL_GAPS)}
        self.report['status'] = 'failed' if critical else 'passed_with_manual_review'
        return self.report


def markdown_report(report):
    counts = report['counts']
    lines = ['# Optimus critical UX/workflow review', '',
        f"Result: **{report['status']}** on `{report['platform']}`. "
        f"{counts['passed']} checks passed; {counts['failed']} failed; {counts['critical']} critical.", '',
        report['limitations'], '', 'No real maintenance was applied. Fixture coverage is intentionally incomplete.', '',
        '## Findings', '']
    failed = [item for item in report['checks'] if item['status'] == 'failed']
    lines.extend([f"- **{item['severity']} — {item['id']}**: {item['reason']}" for item in failed]
                 or ['No failures were detected by the implemented rules. This does not establish that the app has no defects.'])
    lines += ['', '## Manual review still required', '']
    lines.extend(f"- **{item['area']}**: {item['review']}" for item in report['manual_review'])
    lines += ['', '## Evidence and capability claims', '',
        'JSON contains individual observations, geometry, scroll positions, disabled states and selected workflow transitions. '
        'Screenshots are fixture views. Existing feature/capability tables are inventoried for human comparison; their text is not certified by this bot.', '']
    lines.extend(f"- `{item['source']}`: {len(item['sections'])} sections; {len(item['capabilities'])} table entries; {item['status']}."
                 for item in report['documentation_comparison'])
    lines += ['', '## Screenshots', '']
    lines.extend(f"- [{item['name']}]({item['file']})" for item in report['screenshots'])
    return '\n'.join(lines) + '\n'


def github_summary(report):
    counts = report['counts']
    lines = ['### Critical fixture UX/workflow review', '',
        f"**{report['status']}**: {counts['passed']} passed, {counts['failed']} failed, {counts['critical']} critical.", '',
        'No host maintenance was applied. These are deterministic checks with incomplete fixture coverage.', '']
    lines.extend(f"- `{item['id']}`: {item['reason']}" for item in report['checks'] if item['status'] == 'failed')
    lines += ['', 'Download `Optimus-test-results` for this target and inspect `critical-review/critical-review.md`, '
              '`critical-review.json` and the screenshots. Manual review remains required for: '
              + ', '.join(item['area'] for item in report['manual_review']) + '.', '']
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='Explicit directory for fixture evidence and screenshots.')
    parser.add_argument('--github-summary', action='store_true', help='Also append the generated summary to the GitHub Actions summary file.')
    arguments = parser.parse_args(argv)
    summary_destination = None
    if arguments.github_summary:
        value = os.environ.get('GITHUB_STEP_SUMMARY')
        if not value:
            parser.error('--github-summary requires the GitHub Actions summary destination.')
        summary_destination = Path(value).absolute()
        _ordinary_data_path(summary_destination, file=True)
    reviewer = CriticalReview(arguments.output)
    try:
        report = reviewer.run()
    finally:
        reviewer.close()
    text = markdown_report(report)
    for name, content in (('critical-review.json', json.dumps(report, indent=2, ensure_ascii=False) + '\n'),
                          ('critical-review.md', text)):
        path = reviewer.output / name
        _ordinary_data_path(path, file=True)
        path.write_text(content, encoding='utf-8')
    if summary_destination is not None:
        _ordinary_data_path(summary_destination, file=True)
        with summary_destination.open('a', encoding='utf-8') as stream:
            stream.write(github_summary(report))
    print(json.dumps({'status': report['status'], 'counts': report['counts'],
                      'report': str(reviewer.output / 'critical-review.json'),
                      'host_maintenance_applied': False, 'coverage_complete': False}))
    return int(report['counts']['critical'] > 0)


if __name__ == '__main__':
    raise SystemExit(main())
