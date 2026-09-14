import os
import signal
import subprocess
import time


class ManagedProcess:
    def __init__(self, name, command, log_path, env=None, cwd=None):
        self.name = name
        self.command = command
        self.log_path = str(log_path)
        self.env = env
        self.cwd = cwd
        self.process = None
        self._log_file = None

    def start(self):
        if self.process is not None:
            raise RuntimeError(f"{self.name} is already started")

        self._log_file = open(self.log_path, "w", encoding="utf-8", buffering=1)
        self.process = subprocess.Popen(
            self.command,
            stdout=self._log_file,
            stderr=subprocess.STDOUT,
            env=self.env,
            cwd=self.cwd,
            preexec_fn=os.setsid,
            text=True,
        )
        return self

    def is_running(self):
        return self.process is not None and self.process.poll() is None

    @property
    def returncode(self):
        return None if self.process is None else self.process.poll()

    def stop(self, sigint_timeout=8.0, sigterm_timeout=3.0):
        if self.process is None:
            self._close_log()
            return

        if self.is_running():
            self._signal_group(signal.SIGINT)
            if not self._wait_until_exit(sigint_timeout):
                self._signal_group(signal.SIGTERM)
            if self.is_running() and not self._wait_until_exit(sigterm_timeout):
                self._signal_group(signal.SIGKILL)
                self._wait_until_exit(1.0)

        self._close_log()

    def _signal_group(self, sig):
        try:
            os.killpg(os.getpgid(self.process.pid), sig)
        except ProcessLookupError:
            pass

    def _wait_until_exit(self, timeout):
        deadline = time.monotonic() + timeout
        while self.is_running() and time.monotonic() < deadline:
            time.sleep(0.1)
        return not self.is_running()

    def _close_log(self):
        if self._log_file is not None:
            self._log_file.close()
            self._log_file = None
