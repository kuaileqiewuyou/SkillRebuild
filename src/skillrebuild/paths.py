"""资源和数据目录均相对项目根目录定位，不随启动位置改变。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASETS = ROOT / "datasets"
TEMPLATES = ROOT / "templates"
CONFIGS = ROOT / "configs"
