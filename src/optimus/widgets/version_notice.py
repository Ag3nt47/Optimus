"""Bottom-left notice: the running Optimus version and the startup update check.

It matches the bottom-right macOS support package notice (same rounded
panel, green border, amber when something needs attention). The first line is
"Optimus <version>"; the second line follows the startup self-update:
checking GitHub, downloading, installing/restarting, up to date, or why the
update did not apply. Its menu opens the release notes on GitHub.
"""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QMenu, QSizePolicy, QToolButton

from .macos_support_notice import _STYLE, _WARN_STYLE

RELEASES_URL = 'https://github.com/Ag3nt47/Optimus/releases'
_LEFT_STYLE = _STYLE.replace('text-align:right;', 'text-align:left;')
_LEFT_WARN_STYLE = _WARN_STYLE.replace('text-align:right;', 'text-align:left;')
_BUSY_STATES = frozenset(('checking', 'downloading', 'installing', 'restarting'))


def current_version() -> str:
    try:
        from .. import __version__
        return str(__version__)
    except Exception:
        return ''


def describe(state: str, *, version: str = '', detail: str = '') -> tuple[str, bool]:
    """(second line, needs attention) for an update state."""
    target = f' {version}' if version else ''
    text = {
        'idle': '',
        'checking': 'Checking GitHub for updates…',
        'up_to_date': 'Up to date · checked ' + time.strftime('%H:%M'),
        'downloading': f'Downloading Optimus{target} from GitHub…',
        'installing': f'Installing Optimus{target}…',
        'restarting': f'Optimus{target} is ready · restarting…',
        'updated': f'Updated to Optimus{target}',
        'available': f'Optimus{target} is available · download it from GitHub',
        'unavailable': 'Update check unavailable · continuing this version',
        'failed': 'Update not applied · continuing this version',
    }.get(state, '')
    if detail and state in ('downloading', 'installing'):
        text = detail
    return text, state in ('available', 'unavailable', 'failed')


class VersionNotice(QToolButton):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self._owner = window
        self.version = current_version()
        self.state = 'idle'
        self._target = ''
        self.release_url = RELEASES_URL
        self.setObjectName('VersionNotice')
        self.setCursor(Qt.PointingHandCursor)
        self.setPopupMode(QToolButton.InstantPopup)
        self.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.setAccessibleName('Optimus version and update status')
        menu = QMenu(self)
        self.open_notes = QAction('Open release notes on GitHub', self)
        self.open_notes.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(self.release_url)))
        self.copy_version = QAction('Copy version', self)
        self.copy_version.triggered.connect(lambda: QGuiApplication.clipboard().setText('Optimus ' + self.version))
        menu.addAction(self.open_notes)
        menu.addAction(self.copy_version)
        self.setMenu(menu)
        self.set_state('idle')

    def set_state(self, state: str, *, version: str = '', detail: str = '', release_url: str = '') -> None:
        if state != self.state:
            self._target = ''
        self.state = state
        self._target = version or self._target
        version = self._target
        if release_url.startswith(RELEASES_URL):
            self.release_url = release_url
        line, attention = describe(state, version=version, detail=detail)
        mark = '✓ ' if state in ('up_to_date', 'updated') else ''
        title = f'{mark}Optimus {self.version}'.strip() if self.version else f'{mark}Optimus'
        self.setText(title + (f'\n{line}' if line else ''))
        self.setStyleSheet(_LEFT_WARN_STYLE if attention else _LEFT_STYLE)
        tip = line or title
        if detail and detail != line:
            tip += '\n' + detail
        self.setToolTip(tip)
        self.setVisible(True)

    def set_progress(self, value) -> None:
        """Show the update progress window's current phase while busy."""
        if self.state not in _BUSY_STATES or not isinstance(value, dict):
            return
        description = str(value.get('description') or value.get('phase') or '').strip()
        if description:
            first = description.split('. ')[0].rstrip('.')
            self.set_state(self.state, detail=first[:90])

    @property
    def busy(self) -> bool:
        return self.state in _BUSY_STATES
