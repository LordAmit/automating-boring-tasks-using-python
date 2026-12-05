import html
import os
import queue
import random
import time
from typing import List

from qtpy.QtCore import Qt, Slot, QUrl, QTimer
from qtpy.QtGui import QPixmap, QMouseEvent, QKeyEvent, QDesktopServices, \
    QKeySequence
from qtpy.QtWidgets import QWidget, QLabel, QSizePolicy, QVBoxLayout
import argument_handler as argh
import bad_practise_global as bpg
import custom_log as l
import file_walker
import image_index_cache
import image_trash


# Hand-maintained; keep in sync with the Shortcuts table in readme.md.
# None marks a blank separator row.
KEYMAP = [
    ("s", "shuffle images in list"),
    ("Left / Backspace", "previous image"),
    ("Right / Space / n", "next image"),
    ("<  (shift+,)", "previous 10th image"),
    (">  (shift+.)", "next 10th image"),
    ("Delete", "send current image to Trash"),
    None,
    ("f", "toggle full screen mode"),
    ("v", "view image in file browser"),
    ("b", "bookmark current image"),
    ("0", "go to bookmarked image (or where the shuffle started)"),
    None,
    ("1", "landscape images only"),
    ("2", "portrait images only"),
    ("3", "reset all"),
    ("4", "go to the 1st image, in whatever applied sort"),
    ("r", "reverse the current order"),
    ("e", "sort by date (new to old)"),
    ("d", "sort by date (old to new)"),
    ("u", "rescan the folder and rebuild the image index"),
    None,
    ("p", "toggle play/pause"),
    ("t", "pomodoro mode, delay increased to 25 minutes"),
    ("y", "fast mode, delay decreased to 1 second"),
    ("=  /  -", "increase / decrease delay by 1 second"),
    ("+  /  _", "increase / decrease delay by 10 seconds"),
    None,
    ("?", "show this keymap"),
    ("Esc", "hide this keymap"),
]


def keymap_html() -> str:
    """Render KEYMAP as a two-column table so it aligns in any font."""
    rows = []
    for item in KEYMAP:
        if item is None:
            rows.append('<tr><td colspan="2">&nbsp;</td></tr>')
            continue
        key, desc = item
        rows.append(
            '<tr><td align="right"><b>{}</b></td>'
            '<td>&nbsp;&nbsp;&nbsp;{}</td></tr>'.format(
                html.escape(key), html.escape(desc)))
    return '<table align="center" cellpadding="3" cellspacing="0">{}</table>'.format(
        "".join(rows))


class ImageWidget(QWidget):
    def __init__(self):
        self.default_title = "Amit's Image Viewer"
        QWidget.__init__(self)
        self._layout = QVBoxLayout()
        # no margin, so the image reaches the edges of the window
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._image_label = QLabel(self)
        self._image_label.setSizePolicy(QSizePolicy.Ignored,
                                        QSizePolicy.Ignored)
        self._image_label.setAlignment(Qt.AlignCenter)
        self._original_pixmap = None

        # keymap overlay, hidden until ? is pressed
        self._help_overlay = QLabel(self)
        self._help_overlay.setText(keymap_html())
        self._help_overlay.setAlignment(Qt.AlignCenter)
        self._help_overlay.setStyleSheet(
            "background-color: rgba(0, 0, 0, 190); color: white;"
            " font-size: 14px;")
        self._help_overlay.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._help_overlay.hide()

        # delay toast: shows the new slideshow delay briefly, bottom center
        self._delay_toast = QLabel(self)
        self._delay_toast.setAlignment(Qt.AlignCenter)
        self._delay_toast.setStyleSheet(
            "background-color: rgba(0, 0, 0, 170); color: white;"
            " font-size: 28px; padding: 10px 24px; border-radius: 8px;")
        self._delay_toast.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._delay_toast.hide()
        self._delay_toast_timer = QTimer()
        self._delay_toast_timer.setSingleShot(True)
        self._delay_toast_timer.setInterval(2000)
        self._delay_toast_timer.timeout.connect(self._delay_toast.hide)

        # images_list
        self._all_images: List = []

        # properties
        self._shuffle_start_index = 0
        self._bookmark_path: str = None  # set by b, read by 0
        self._current_index = 0
        self.is_full_screen: bool = False
        # self.is_playing: bool = False
        self.is_playing: bool = bpg.autoplay
        self._seed = time.time()

        # timer
        self.timer = QTimer()
        self.timer.setInterval(bpg.pause_secs * 1000)
        self.timer.timeout.connect(self.play_image_next)

        random.seed(self._seed)

        # self._all_images: List = file_walker.walk(sys.argv[1])

        # self._set_image(self._current_index)
        self._layout.addWidget(self._image_label)
        self.setLayout(self._layout)
        # index refresh: a background scan posts messages to this queue,
        # and the timer applies them on the GUI thread
        self._refresh_queue = None
        self._refresh_is_full = False
        self._index_poll = QTimer()
        self._index_poll.setInterval(300)
        self._index_poll.timeout.connect(self._drain_index_refresh)

        self.initialize_images()
        if bpg.shuffle_from_start:
            self.image_shuffle()
        self._set_start_image()
        self.start_index_refresh()

    def _set_start_image(self):
        self.start_image = argh.get_start_image_path()
        if self.start_image:
            l.log("setting start image: "+self.start_image)
            index = self.get_index_from_image_path(
                    self.start_image)
            self._set_image(index)
            self._current_index = index


    def initialize_images(self, mode=None, current_image_path=None,
                          to_sort: bool = False,
                          reverse_sort: bool = False):
        self._all_images: List = file_walker.walk(mode, is_sorted=to_sort,
                                                  reverse_sort=reverse_sort)
        self._current_index = 0
        self._shuffle_start_index = 0
        if current_image_path:
            self._current_index = self.get_index_from_image_path(
                current_image_path)
            self._shuffle_start_index = self._current_index
        self._set_image(self._current_index)

    def is_image_landscape(self, image: QPixmap):
        if image.width() / image.height() > 1:
            return True
        else:
            return False

    def get_index_from_image_path(self, image_path: str):
        # for i in range(0, len(self._all_images)):
        #     if self._all_images[i] is image_path:
        #         return i

        try:
            return self._all_images.index(image_path)
        except ValueError:
            l.log("requested image {} not found. returning 0.".format(image_path))
            return 0

    def image_shuffle(self):
        l.log("shuffle")
        image_path = self._all_images[self._current_index]
        self._seed = time.time()
        random.seed(self._seed)
        random.shuffle(self._all_images)
        self._current_index = self.get_index_from_image_path(image_path)
        self._set_image(self._current_index)
        self._shuffle_start_index = self._current_index

        # self._current_index = 0
        # self._set_image(self._current_index)

    def reverse_sort(self):
        l.log("reversing current sort")
        l.log("current index: " + str(self._current_index))
        current_image_path = self._all_images[self._current_index]
        self._all_images.reverse()
        self._current_index = self.get_index_from_image_path(current_image_path)


    def reset_all(self):
        """Reload every image from both folders, dropping any 1/2 filter.
        Reshuffles like 1/2 do, and lands on index 0 of the new list."""
        l.log("reset all: reloading unfiltered image list")
        self.initialize_images()
        if bpg.shuffle_from_start:
            self.image_shuffle()
            self._set_image(0)

    def _index(self) -> image_index_cache.ImageIndex:
        return image_index_cache.get_index(argh.get_path())

    def start_index_refresh(self, full: bool = False) -> bool:
        """Compare the image index with the folder in the background.
        full=True lists every folder and reads every file's date again."""
        if self._refresh_queue is not None:
            return False
        l.log("index refresh started, full: " + str(full))
        self._refresh_is_full = full
        self._refresh_queue = image_index_cache.start_refresh(
            self._index(), full)
        self._index_poll.start()
        return True

    def _drain_index_refresh(self):
        while self._refresh_queue is not None:
            try:
                message = self._refresh_queue.get_nowait()
            except queue.Empty:
                return
            kind = self._index().apply(message)
            if kind == "structure":
                self._merge_image_list()
            elif kind == "done":
                self._finish_index_refresh()
                if self._refresh_is_full:
                    self.flash_toast("rescan done: {} images".format(
                        len(self._all_images)))
            elif kind == "error":
                l.log("index refresh failed: " + str(message[1]))
                self._finish_index_refresh()
                if self._refresh_is_full:
                    self.flash_toast("rescan failed")

    def _finish_index_refresh(self):
        self._refresh_queue = None
        self._index_poll.stop()

    def _merge_image_list(self):
        """Bring the list in line with the index after a refresh. Images that
        are gone leave the list, new ones go to the end, and the order and
        the image on screen stay as they are."""
        new_list = file_walker.walk(file_walker.get_mode())
        new_set = set(new_list)
        old_set = set(self._all_images)
        added = [image for image in new_list if image not in old_set]
        removed = len(old_set - new_set)
        if not added and not removed:
            return
        current = None
        if self._all_images:
            current = self._all_images[self._current_index]
        self._all_images = [image for image in self._all_images
                            if image in new_set] + added
        l.log("index refresh: {} added, {} removed".format(
            len(added), removed))
        if current in new_set:
            self._current_index = self._all_images.index(current)
        elif self._all_images:
            self._set_image(self._current_index)
        self.flash_toast("+{} / -{} images".format(len(added), removed))

    def sort_by_date(self, reverse_sort: bool = False):
        l.log("sorting images by date")
        l.log("current index: " + str(self._current_index))
        current_image_path = self._all_images[self._current_index]
        self.initialize_images(mode=file_walker.get_mode(),
                               current_image_path=current_image_path,
                               to_sort=True,
                               reverse_sort=reverse_sort)
        missing = self._index().missing_dates()
        if missing:
            self.flash_toast("dates still loading: {} left".format(missing))

    def image_next(self, step: int = 1):
        l.log("next")
        self._current_index += step
        if self._current_index > len(self._all_images):
            self._current_index = 0
        self._set_image(self._current_index)
        # self.setFocus()

    def image_previous(self, step: int = 1):
        l.log("previous")
        self._current_index -= step
        if self._current_index <= -1 * len(self._all_images):
            self._current_index = 0
        self._set_image(self._current_index)

    def image_delete(self):
        l.log("delete: " + self._all_images[self._current_index])
        image_path = self._all_images[self._current_index]
        try:
            moved_to = image_trash.move_to_trash(
                image_path, argh.get_path())
        except OSError as error:
            l.log("delete failed: {}".format(error))
            self.flash_toast("could not delete: {}".format(error))
            return
        if moved_to != image_trash.SYSTEM_TRASH:
            self.flash_toast("moved to " + image_trash.HOLDING_FOLDER_NAME)
        self._all_images.remove(image_path)
        self._index().forget(image_path)
        self._set_image(self._current_index)

    def _set_image(self, index):
        if index > len(self._all_images) - 1 or index < -1 * len(
                self._all_images):
            l.log("error: resetting again")
            index = 0
        self._current_index = index
        l.log("setting image")
        self._original_pixmap = QPixmap(self._all_images[self._current_index])
        while self._original_pixmap.isNull() and self._drop_if_gone(
                self._all_images[self._current_index]):
            if not self._all_images:
                return
            if self._current_index > len(self._all_images) - 1:
                self._current_index = 0
            self._original_pixmap = QPixmap(
                self._all_images[self._current_index])
        l.log("image: {} {}".format(self._original_pixmap.width(),
                                    self._original_pixmap.height()))
        self._scale_and_display_image()
        self.set_title(self._all_images[self._current_index])

    def _drop_if_gone(self, image_path: str) -> bool:
        """Remove image_path from the list and the index when the file no
        longer exists. Nothing is removed while the root folder itself is
        unreachable, so an unmounted share does not empty the index."""
        if not os.path.isdir(argh.get_path()) or os.path.exists(image_path):
            return False
        l.log("image is gone, dropping it: " + image_path)
        self._all_images.remove(image_path)
        self._index().forget(image_path)
        return True

    def _scale_and_display_image(self):
        if self._original_pixmap and not self._original_pixmap.isNull():
            size = self._image_label.size()
            if size.width() <= 0 or size.height() <= 0:
                return

            if hasattr(self._original_pixmap, "scaledToFit"):
                scaled_pixmap = self._original_pixmap.scaledToFit(
                    size.width(), size.height())
            else:
                scaled_pixmap = self._original_pixmap.scaled(
                    size.width(),
                    size.height(),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
            self._image_label.setPixmap(scaled_pixmap)

    # def set_line_edit(self, edit_line: QLineEdit):
    #     self._line_edit = edit_line

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.image_next()
        elif event.button() == Qt.MouseButton.RightButton:
            self.image_previous()

    @Slot()
    def _browse_event(self):
        arguments: str = os.path.dirname(
            self.get_current_image_path_str())
        url_path = QUrl.fromLocalFile(arguments)
        l.log("opening folder: " + url_path.toString())
        QDesktopServices.openUrl(url_path)

    def set_title(self, image_path):
        new_title = self.default_title + image_path
        l.log("setting title: " + new_title)
        self.setWindowTitle(new_title)

    def keyReleaseEvent(self, event: QKeyEvent):
        key = event.key()
        text = event.text()

        l.log("Key event at top_level_widget: " + str(key) + " " + QKeySequence(
            key).toString() + "text: " +text)
        if key == Qt.Key_S:
            l.log("Key S")
            self.image_shuffle()
        elif key == Qt.Key_Left or key == Qt.Key_Backspace:
            l.log("Key left or backspace")
            self.image_previous()
        elif key == Qt.Key_Right or key == Qt.Key_N or key == Qt.Key_Space:
            l.log("Key Right / N / Space")
            self.image_next()
        elif key == Qt.Key_Greater:
            l.log("> pressed")
            self.image_next(10)
        elif key == Qt.Key_Less:
            l.log("< pressed")
            self.image_previous(10)
        elif key == Qt.Key_Delete:
            l.log("Key Delete")
            self.image_delete()
        elif key == Qt.Key_F:
            l.log("Key F")
            if self.is_full_screen:
                self.showNormal()
            else:
                self.showFullScreen()
            # toggle
            self.is_full_screen = not self.is_full_screen
        elif key == Qt.Key_V:
            l.log("Key V")
            self._browse_event()
        elif key == Qt.Key_B:
            l.log("Key B / bookmark current image")
            self._bookmark_path = self.get_current_image_path_str()
        elif key == Qt.Key_1:
            l.log("Key 1 --> landscape mode")
            self.initialize_images("landscape/", current_image_path=self.start_image)
            if bpg.shuffle_from_start:
                self.image_shuffle()
        elif key == Qt.Key_2:
            l.log("Key 2 --> Portrait mode")
            self.initialize_images("portrait/", current_image_path=self.start_image)
            if bpg.shuffle_from_start:
                self.image_shuffle()
        elif key == Qt.Key_0:
            l.log("Key 0 --> go to bookmark")
            if self._bookmark_path:
                self._current_index = self.get_index_from_image_path(
                    self._bookmark_path)
            elif self._shuffle_start_index != 0:
                self._current_index = self._shuffle_start_index
            else:
                self._current_index = 0
            self._set_image(self._current_index)
        elif key == Qt.Key_R:
            self.reverse_sort()
        elif key == Qt.Key_D:
            self.sort_by_date()
        elif key == Qt.Key_E:
            self.sort_by_date(reverse_sort=True)
        elif key == Qt.Key_U:
            l.log("Key U / rescan folder")
            if self.start_index_refresh(full=True):
                self.flash_toast("rescanning")
            else:
                self.flash_toast("scan already running")
        elif key == Qt.Key_3:
            l.log("Key 3 / Reset all")
            self.reset_all()
        elif key == Qt.Key_4:
            l.log("Key 4 / Set image to 0th Index in whatever sort")
            self._set_image(index=0)
        elif key == Qt.Key_P:
            l.log("Key P / Play / Pause")
            self.toggle_play()
        # timer
        elif key == Qt.Key_Equal:
            l.log("equal pressed")
            self.increase_timer()
        elif key == Qt.Key_Plus:
            l.log("+ pressed")
            self.increase_timer(10)
        elif key == Qt.Key_Minus:
            l.log("dash pressed")
            self.decrease_timer()
        elif key == Qt.Key_Underscore:
            l.log("- pressed")
            self.decrease_timer(10)
        elif key == Qt.Key_Y:
            l.log("Y pressed")
            self.decrease_timer(bpg.max_pause_secs)
        elif key == Qt.Key_T:
            l.log("T pressed")
            self.increase_timer(bpg.max_pause_secs)
        elif key == Qt.Key_Question:
            l.log("? pressed / show keymap")
            self.show_help()
        elif key == Qt.Key_Escape:
            l.log("Esc pressed / hide keymap")
            self.hide_help()

        if self.is_playing:
            self.play()
        else:
            self.pause()

        self.setFocus()
        # self.set_title(self.get_current_image_path_str())

    def toggle_play(self):
        self.is_playing = not self.is_playing
        l.log(
            str.format(
                "toggle auto play from {} to {}",
                (str(self.is_playing)),
                (str(not self.is_playing)))
            )
        if self.is_playing:
            self.play()
            self.flash_toast("playing")
        else:
            self.pause()
            self.flash_toast("paused")

    def play(self):
        l.log("slideshow running")
        # self.is_playing = True
        self.timer.start()

    def pause(self):
        l.log("slideshow paused")
        # self.is_playing = False
        self.timer.stop()

    def play_image_next(self):
        if self.is_playing:
            l.log("play_image_next - auto_play: "
                  + str(self.is_playing)
                  + ", current_index: "
                  + str(self._current_index))
            self.image_next()
        else:
            l.log("stopping: auto_play: " + str(self.is_playing))
            self.timer.stop()

    def increase_timer(self, time=1):
        if (bpg.pause_secs + time) >= bpg.max_pause_secs:
            bpg.pause_secs = bpg.max_pause_secs
        else:
            bpg.pause_secs += time
        l.log("increasing pause_secs for autoplay: " + str(bpg.pause_secs))
        self.timer.setInterval(bpg.pause_secs * 1000)
        self.flash_delay()

    def decrease_timer(self, time=1):
        if (bpg.pause_secs - time) < bpg.least_pause_secs:
            # l.log(
            #     "ignoring decrease timer command as current value too low: " + str(
            #         bpg.pause_secs))
            bpg.pause_secs = bpg.least_pause_secs
        else:
            bpg.pause_secs -= time
        l.log("decreasing pause_secs for autoplay: " + str(bpg.pause_secs))
        self.timer.setInterval(bpg.pause_secs * 1000)
        self.flash_delay()

    def show_help(self):
        self._help_overlay.setGeometry(self.rect())
        self._help_overlay.raise_()
        self._help_overlay.show()

    def hide_help(self):
        self._help_overlay.hide()

    def flash_delay(self):
        self.flash_toast("{} s".format(bpg.pause_secs))

    def flash_toast(self, text: str):
        """Show text for 2 s at the bottom center. Repeated calls update the
        text and restart the countdown; only one toast ever exists."""
        self._delay_toast.setText(text)
        self._delay_toast.adjustSize()
        self._position_delay_toast()
        self._delay_toast.raise_()
        self._delay_toast.show()
        self._delay_toast_timer.start()

    def _position_delay_toast(self):
        size = self._delay_toast.size()
        x = (self.width() - size.width()) // 2
        y = self.height() - size.height() - 40
        self._delay_toast.move(x, y)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._scale_and_display_image()
        self._help_overlay.setGeometry(self.rect())
        self._position_delay_toast()

    def get_current_image_path_str(self) -> str:
        return self._all_images[self._current_index]
