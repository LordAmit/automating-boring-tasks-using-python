import os

from qtpy.QtWidgets import (QMainWindow, QApplication, QSizePolicy, QWidget)
from qtpy.QtGui import QResizeEvent, QKeyEvent, QDesktopServices
from qtpy.QtCore import QSize, Slot, QUrl
import bad_practise_global as bpg
import custom_log as l
from qtpy.QtCore import Qt
# from main_level_widget import MainWidget
from image_widget import ImageWidget
import argument_handler as argh
import mount_prompt

if __name__ == '__main__':
    l.disable()
    import sys

    app = QApplication(sys.argv)
    # --path may be on a network share that is not mounted yet.
    if not mount_prompt.ensure_reachable(argh.get_path(),
                                         argh.get_mount_url()):
        sys.exit(1)
    image_widget = ImageWidget()
    image_widget.show()
    image_widget.resize(500, 500)
    # window.resize(bpg.screen_width, bpg.screen_height)
    sys.exit(app.exec_())
