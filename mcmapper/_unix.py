"""Bits shared by the macOS and Linux backends."""

import fcntl
import os
import time


class SingleInstance:
    """Lock file; starting the app again drops a 'show' file that the
    running copy notices and answers by showing its window."""

    def __init__(self, name="MCControllerMapper"):
        from .profiles import APP_DIR
        os.makedirs(APP_DIR, exist_ok=True)
        self._show = os.path.join(APP_DIR, "show.request")
        self._fh = open(os.path.join(APP_DIR, "instance.lock"), "w")
        try:
            fcntl.flock(self._fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.already_running = False
        except OSError:
            self.already_running = True

    def signal_show(self):
        with open(self._show, "w") as f:
            f.write(str(time.time()))

    def show_requested(self):
        if os.path.exists(self._show):
            try:
                os.remove(self._show)
            except OSError:
                pass
            return True
        return False
