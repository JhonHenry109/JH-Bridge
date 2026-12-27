"""Gera os arquivos de demonstração em demo/Mercado_Oliveira."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.services.demo_files import build_demo_files  # noqa: E402

if __name__ == "__main__":
    target = build_demo_files(ROOT / "demo" / "Mercado_Oliveira")
    print(f"Arquivos de demonstração gerados em: {target}")
    for p in sorted(target.iterdir()):
        print(f"  {p.name} ({p.stat().st_size} bytes)")
