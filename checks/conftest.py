import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from hsllmtest.cli import init


def pytest_configure(config):
    directory = TemporaryDirectory()
    project = Path(directory.name).resolve()
    init(project)
    sys.path.insert(0, str(project))
    config.add_cleanup(lambda: sys.path.remove(str(project)))
    config.add_cleanup(directory.cleanup)
