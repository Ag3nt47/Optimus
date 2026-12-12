"""An always-visible X that closes Optimus, with a confirmed force-quit fallback."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QSizePolicy


class WindowCloseButton(QPushButton):
    def __init__(self, owner, parent=None):
        super().__init__('✕', parent)
        self.setObjectName('WindowClose')
        self.setAutoDefault(False)
        self.setDefault(False)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(40, 34)
        self.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.setAccessibleName('Close Optimus')
        self.setToolTip('Close Optimus. If active work or a pending question keeps it open, '
                        'you can choose to force quit.')
        self.setAccessibleDescription(self.toolTip())
        self.setStyleSheet('QPushButton {background:#101925;color:#d6e2f0;border:1px solid #33455d;'
            'border-radius:7px;padding:6px 10px;font-size:16px;font-weight:800;}'
            'QPushButton:hover {background:#b32636;color:white;border-color:#ff7483;}'
            'QPushButton:pressed {background:#8f1728;}'
            'QPushButton:focus {border:2px solid white;}')
        callback = getattr(owner, 'request_window_close', None)
        self.setEnabled(callable(callback))
        if callable(callback):
            self.clicked.connect(callback)
