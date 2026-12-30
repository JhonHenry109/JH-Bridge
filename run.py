"""Inicia o JH Bridge a partir do código-fonte."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "--validate-bridge":
    from app.connect.inbox import child
    sys.exit(child(*sys.argv[2:]))

from app.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
