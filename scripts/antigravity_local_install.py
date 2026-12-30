#!/usr/bin/env python3
"""将当前工作区打包为干净的 Antigravity 原生插件目录并调用 agy plugin install 安装。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parent.parent
PLUGIN_NAME = "starbridge"
BUNDLE_FILES = (
    ".antigravity-plugin/plugin.json",
    "mcp_config.json",
    "pyproject.toml",
    "uv.lock",
    "README.md",
    "LICENSE",
    "integrations/plugin/launch.py",
)
BUNDLE_DIRS = (
    "skills/starbridge-starccm",
    "src/starbridge",
)


def _ignore_junk(_directory: str, names: list[str]) -> set[str]:
    return {name for name in names if name == "__pycache__" or name.endswith((".pyc", ".pyo"))}


def stage_bundle(dest: Path, root: Path = ROOT) -> Path:
    """将插件运行与发现所需的最小文件集复制到 dest（排除 .git、outputs、tests 与仓库根 AGENTS.md）。"""
    dest.mkdir(parents=True, exist_ok=True)
    for rel in BUNDLE_FILES:
        src = root / rel
        if not src.is_file():
            raise FileNotFoundError(f"missing required plugin file: {rel}")
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    for rel in BUNDLE_DIRS:
        src = root / rel
        if not src.is_dir():
            raise FileNotFoundError(f"missing required plugin directory: {rel}")
        shutil.copytree(src, dest / rel, ignore=_ignore_junk, symlinks=False)
    return dest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-only", action="store_true", help="only stage and validate the clean plugin bundle")
    parser.add_argument("--output-dir", type=Path, help="directory to write the staged bundle (implies keeping it)")
    parser.add_argument("--replace", action="store_true", help="uninstall existing starbridge plugin before installing")
    parser.add_argument("--no-validate", action="store_true", help="skip agy plugin validate --strict before install")
    args = parser.parse_args()

    temp_root: Path | None = None
    try:
        if args.output_dir is not None:
            bundle_dir = args.output_dir.resolve()
            if bundle_dir.exists():
                raise ValueError(f"output directory already exists: {bundle_dir}")
        else:
            temp_root = Path(tempfile.mkdtemp(prefix="starbridge-agy-plugin-"))
            bundle_dir = temp_root / PLUGIN_NAME

        stage_bundle(bundle_dir)
        print(f"Source: {ROOT}", flush=True)
        print(f"Staged bundle: {bundle_dir}", flush=True)

        agy = shutil.which("agy")
        if agy is None:
            if args.stage_only:
                print("Skipped agy validation: agy CLI not found on PATH.", flush=True)
                return 0
            raise FileNotFoundError("agy CLI not found on PATH")

        if not args.no_validate:
            subprocess.run([agy, "plugin", "validate", str(bundle_dir), "--strict"], check=True)

        if args.stage_only:
            return 0

        if args.replace:
            subprocess.run([agy, "plugin", "uninstall", PLUGIN_NAME], check=False)
        subprocess.run([agy, "plugin", "install", str(bundle_dir)], check=True)
        print("Antigravity plugin installed. Verify with `agy plugin list --json`.", flush=True)
        return 0
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        print(f"Antigravity plugin install failed: {error}", file=sys.stderr)
        return 1
    finally:
        if temp_root is not None and not args.stage_only:
            shutil.rmtree(temp_root, ignore_errors=True)
        elif temp_root is not None and args.stage_only and args.output_dir is None:
            print(f"Temporary bundle kept at: {temp_root / PLUGIN_NAME}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
