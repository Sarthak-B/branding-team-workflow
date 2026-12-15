"""Creator Studio agent package.

On a computer set up by an older version, the runner's settings folder had another ~/.<name>-studio name.
The service scripts move it to ~/.creator-studio before the runner starts; this does the same as a safety net
(for a runner started by hand), recognising the folder by the pairing token inside it."""
from pathlib import Path as _Path


def _settings_folder():
    new = _Path.home() / ".creator-studio"
    if new.exists():
        return
    try:
        for d in _Path.home().glob(".*-studio"):
            if d != new and d.is_dir() and (d / "runner-token").exists():
                d.rename(new)
                break
    except Exception:
        pass


_settings_folder()
