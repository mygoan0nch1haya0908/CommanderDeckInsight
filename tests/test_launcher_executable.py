from pathlib import Path


PROJECT_ROOT = Path(__file__).parents[1]
LAUNCHER = PROJECT_ROOT / "CommanderDeckInsight.exe"


def test_windows_launcher_is_built_in_project_root():
    """发布目录必须包含可双击启动的 Windows PE 文件。"""
    assert LAUNCHER.is_file()
    assert LAUNCHER.stat().st_size > 4096
    assert LAUNCHER.read_bytes()[:2] == b"MZ"
