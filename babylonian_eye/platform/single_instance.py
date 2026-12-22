"""Контроль единственного экземпляра приложения и активация запущенного экземпляра.

На Windows единственность обеспечивает мьютекс (`CreateMutexW`), на остальных
платформах — блокировка файла через `fcntl.flock`. Активация выполняется через
локальный сервер Qt (`QLocalServer` / `QLocalSocket`).
"""

import ctypes
import logging
import sys
from typing import IO

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from babylonian_eye.core.paths import ensure_data_dir, get_data_dir


logger = logging.getLogger(__name__)

SERVER_NAME = "babylonian_eye_single_instance"
MUTEX_NAME = "Local\\babylonian_eye_single_instance"
LOCK_FILENAME = "babylonian_eye.lock"
ERROR_ALREADY_EXISTS = 183


class SingleInstance(QObject):
    """Определяет первый экземпляр и принимает запросы активации."""

    activation_requested = Signal()

    def __init__(self) -> None:
        """Создать объект без захвата блокировки."""
        super().__init__()
        self._mutex_handle: int | None = None
        self._lock_file: IO[str] | None = None
        self._server: QLocalServer | None = None

    def acquire(self) -> bool:
        """Захватить блокировку. Вернуть False, если приложение уже запущено."""
        if not self._acquire_lock():
            return False
        self._start_server()
        return True

    def notify_existing(self, timeout_ms: int = 1000) -> bool:
        """Отправить запрос активации запущенному экземпляру."""
        socket = QLocalSocket()
        socket.connectToServer(SERVER_NAME)
        if not socket.waitForConnected(timeout_ms):
            logger.warning("Не удалось связаться с запущенным экземпляром: %s", socket.errorString())
            return False
        socket.write(b"activate")
        socket.flush()
        socket.waitForBytesWritten(timeout_ms)
        socket.disconnectFromServer()
        return True

    def release(self) -> None:
        """Освободить блокировку и остановить сервер активации."""
        if self._server is not None:
            self._server.close()
            self._server.deleteLater()
            self._server = None
        if self._mutex_handle is not None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle.restype = ctypes.c_int
            kernel32.CloseHandle(self._mutex_handle)
            self._mutex_handle = None
        if self._lock_file is not None:
            self._lock_file.close()
            self._lock_file = None

    def _acquire_lock(self) -> bool:
        if sys.platform == "win32":
            return self._acquire_win_mutex()
        return self._acquire_file_lock()

    def _acquire_win_mutex(self) -> bool:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        error = ctypes.get_last_error()
        if not handle:
            raise OSError(error, "CreateMutexW завершилась с ошибкой")
        if error == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle.restype = ctypes.c_int
            kernel32.CloseHandle(handle)
            return False
        self._mutex_handle = handle
        return True

    def _acquire_file_lock(self) -> bool:
        import fcntl

        ensure_data_dir()
        lock_path = get_data_dir() / LOCK_FILENAME
        lock_file = lock_path.open("a+", encoding="utf-8")
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            lock_file.close()
            return False
        self._lock_file = lock_file
        return True

    def _start_server(self) -> None:
        server = QLocalServer(self)
        server.newConnection.connect(self._handle_connection)
        if not server.listen(SERVER_NAME):
            QLocalServer.removeServer(SERVER_NAME)
            if not server.listen(SERVER_NAME):
                logger.warning("Не удалось запустить сервер активации: %s", server.errorString())
                return
        self._server = server

    def _handle_connection(self) -> None:
        if self._server is None:
            return
        socket = self._server.nextPendingConnection()
        if socket is None:
            return
        socket.readAll()
        socket.disconnectFromServer()
        socket.deleteLater()
        self.activation_requested.emit()
