"""Bottom-left version notice mirrors the startup update check."""
import os
from types import SimpleNamespace

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtWidgets import QApplication

from optimus import __version__
from optimus.widgets.version_notice import VersionNotice, describe


@pytest.fixture(scope='module')
def qapp():
    return QApplication.instance() or QApplication([])


def test_shows_current_version_and_update_steps(qapp):
    notice = VersionNotice(SimpleNamespace())
    assert notice.text() == 'Optimus ' + __version__
    notice.set_state('checking')
    assert 'Checking GitHub' in notice.text() and notice.busy
    notice.set_state('downloading', version='9.9.9')
    notice.set_progress({'phase': 'Download', 'description': 'Verifying the download. More text.'})
    assert notice.text().endswith('Verifying the download') and notice.busy
    notice.set_state('restarting', version='9.9.9')
    assert '9.9.9 is ready' in notice.text()
    notice.set_state('up_to_date')
    assert notice.text().startswith('✓ Optimus') and not notice.busy


def test_attention_states_use_the_amber_style(qapp):
    notice = VersionNotice(SimpleNamespace())
    notice.set_state('failed', detail='network down')
    assert '#b7842b' in notice.styleSheet() and 'network down' in notice.toolTip()
    notice.set_state('up_to_date')
    assert '#2f8f5b' in notice.styleSheet()
    assert describe('available', version='1.2.3') == ('Optimus 1.2.3 is available · download it from GitHub', True)


def test_release_link_is_limited_to_the_official_releases(qapp):
    notice = VersionNotice(SimpleNamespace())
    notice.set_state('available', version='1.2.3', release_url='https://example.com/evil')
    assert notice.release_url == 'https://github.com/Ag3nt47/Optimus/releases'
    notice.set_state('available', release_url='https://github.com/Ag3nt47/Optimus/releases/tag/v1.2.3')
    assert notice.release_url.endswith('/tag/v1.2.3')
