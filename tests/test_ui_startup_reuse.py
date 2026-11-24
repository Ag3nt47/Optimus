"""Historical startup results stay distinct from work done in the current run."""
import os
import threading

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtWidgets import QApplication, QWidget

from optimus.ui import OptimizationProgressWindow
from optimus.worker_totals import WorkerResourceTotals


@pytest.mark.parametrize('worker,title,evidence_key', [
    ('software_updates', 'Review or update configured software', 'app_scan'),
    ('driver_updates', 'Install approved driver updates', 'driver_scan'),
    ('driver_updates', 'Review available driver updates', 'driver_scan'),
])
def test_reused_startup_result_does_not_replay_progress_or_resource_totals(worker, title, evidence_key):
    app = QApplication.instance() or QApplication([])
    owner = QWidget()
    dialog = OptimizationProgressWindow(owner, threading.Event())
    note = 'Reused the completed startup result; no new scan or installer ran.'
    prior_totals = WorkerResourceTotals('software_updates')
    prior_totals.observe({'item_progress': {'key': 'software:update:Fixture.One',
        'phase': 'download', 'downloaded_bytes': 100, 'download_total_bytes': 100,
        'bytes_source': 'winget_native', 'bytes_estimated': False}})
    outcome = {'startup_reused': True, 'note': note,
        evidence_key: {'status': 'completed', 'complete': True, 'summary': '1 update found at startup.'},
        'startup_result': {'resource_totals': prior_totals.snapshot(),
                           'items': [{'id': 'Fixture.One', 'status': 'completed'}]}}
    try:
        dialog.configure_workers({'software_updates_enabled': True, 'driver_updates_enabled': True})
        dialog.update_progress({'stage': title, 'stage_status': 'completed', 'startup_reused': True,
            'percentage': 20, 'description': note,
            'item_progress': {'key': 'software:update:Fixture.One', 'label': 'Earlier download',
                              'phase': 'download', 'percent': 100}})
        card = dialog.worker_cards[worker]
        assert card.status.text() == 'Startup result reused'
        assert card._item_progress is None
        assert not card._elapsed_active
        assert card.progress.format() == 'Startup result reused; no new work'
        assert 'startup result reused' in card.completion.text()

        dialog.finish({'status': 'completed', 'stages': [
            {'title': title, 'status': 'completed', 'result': outcome}]})
        assert card.status.text() == 'Startup result reused'
        assert note in card.details.toolTip()
        assert '1 update found at startup.' in card.details.toolTip()
        assert card._resource_totals.get('downloaded_bytes', 0) == 0
        assert card._resource_totals.get('installed_items', 0) == 0
        assert dialog.resource_comparison.snapshot['downloaded_known'] is False
        assert not card.activity_ring.active
    finally:
        dialog.completed = True
        dialog.close()
        owner.close()
        dialog.deleteLater()
        owner.deleteLater()
        app.processEvents()
