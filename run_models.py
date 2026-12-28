"""模型实验命令行入口。"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from skillrebuild.run_models import cli


if __name__ == "__main__":
    raise SystemExit(cli())
