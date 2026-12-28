from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from ...model_settings import model_settings_root


class CredentialPaths:
    def __init__(self):
        self._root: ContextVar[Path | None] = ContextVar("credential_root", default=None)

    @property
    def data_dir(self) -> Path:
        return (self._root.get() or model_settings_root()) / "models"

    @contextmanager
    def use(self, root: Path):
        token = self._root.set(root)
        try:
            yield
        finally:
            self._root.reset(token)


settings = CredentialPaths()
