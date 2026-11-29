"""Escolhe a implementação do sistema operacional atual.

Cada módulo (macos, windows, linux) expõe a mesma interface:
  KEY, LABEL
  gpu() -> (percentual | None, nome | None)
  disk_root() -> str
  inventory() -> [{key, name, target}]      apps instalados
  exists(target) -> bool
  launch(target, args) -> None               levanta OSError se falhar
  extract_icon(target, out_base) -> Path | None
"""

from __future__ import annotations

import sys

if sys.platform == "darwin":
    from . import macos as current
elif sys.platform == "win32":
    from . import windows as current
else:
    from . import linux as current

__all__ = ["current"]
