"""Fornax Windows desktop application and offline batch entry point."""
import argparse
import os
import sys
import traceback
from pathlib import Path

from necessity.engine import Engine, STREET_PERSON_CONF
from necessity.results import IMG_EXT, process_one


def app_root():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def batch(root, source, output, conf, street):
    sources = sorted(source.iterdir()) if source.is_dir() else [source]
    sources = [p for p in sources if p.is_file() and p.suffix.lower() in IMG_EXT]
    if not sources:
        raise ValueError(f"找不到可分析的图片：{source}")
    output.mkdir(parents=True, exist_ok=True)
    engine = Engine(str(root), conf=conf)
    engine.person_floor = STREET_PERSON_CONF if street else 0
    failed = False
    for image_path in sources:
        try:
            process_one(engine, image_path, output)
        except Exception as error:
            failed = True
            with (output / "处理错误.log").open("a", encoding="utf-8") as log:
                log.write(f"{image_path}: {error}\n")
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description="Fornax 本地桌面版")
    parser.add_argument("--input", type=Path, help="无窗口处理图片或目录")
    parser.add_argument("--output", type=Path, help="结果目录")
    parser.add_argument("--street", action="store_true", help="街景行人精确模式")
    parser.add_argument("--conf", type=float, default=0.25, help="检测置信度下限")
    args = parser.parse_args()
    if not 0.05 <= args.conf <= 1:
        parser.error("--conf 须在 0.05 到 1 之间")
    root = app_root()
    if args.input:
        source = args.input.resolve()
        output = args.output or root / "输出" / (source.stem or "批处理")
        return batch(root, source, output, args.conf, args.street)
    from native_ui import run
    run(root, output_dir=args.output or root / "输出", conf=args.conf, street=args.street)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        if sys.stderr is not None:
            traceback.print_exc()
        else:
            import tempfile
            with tempfile.NamedTemporaryFile(mode="w", prefix="Fornax-error-",
                                             suffix=".log", encoding="utf-8", delete=False) as log:
                traceback.print_exc(file=log)
            if "--input" not in sys.argv and os.name == "nt":
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, "无法启动。错误日志：" + log.name, "Fornax", 0x10)
        sys.exit(1)
