"""验证原生 Antigravity 插件清单、MCP 配置、版本同步脚本与 agy CLI 严格校验。"""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SUPPORTED_PLUGIN_FIELDS = {
    "name",
    "displayName",
    "version",
    "description",
    "author",
    "homepage",
    "repository",
    "logo",
    "suggestedPrompts",
    "disabled",
}


class AntigravityPluginTests(unittest.TestCase):
    def test_manifest_fields_and_version_parity(self):
        manifest_path = ROOT / ".antigravity-plugin" / "plugin.json"
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))

        self.assertEqual(manifest["name"], "starbridge")
        self.assertEqual(manifest["displayName"], "StarBridge")
        self.assertEqual(manifest["version"], pkg["version"])
        self.assertTrue(set(manifest.keys()).issubset(SUPPORTED_PLUGIN_FIELDS))
        self.assertIsInstance(manifest["description"], str)
        self.assertGreater(len(manifest["description"].strip()), 20)
        prompts = manifest.get("suggestedPrompts")
        self.assertIsInstance(prompts, list)
        self.assertEqual(len(prompts), 3)
        self.assertTrue(all(isinstance(p, str) and p.strip() for p in prompts))

    def test_mcp_config_resolves_shared_launcher(self):
        mcp_path = ROOT / "mcp_config.json"
        self.assertTrue(mcp_path.is_file())
        config = json.loads(mcp_path.read_text(encoding="utf-8"))
        servers = config.get("mcpServers", {})
        self.assertIn("starbridge", servers)
        entry = servers["starbridge"]
        self.assertEqual(entry["command"], "python3")
        self.assertEqual(entry["args"], ["${PLUGIN_ROOT}/integrations/plugin/launch.py"])

        resolved = Path(entry["args"][0].replace("${PLUGIN_ROOT}", str(ROOT)))
        self.assertTrue(resolved.is_file(), f"Missing MCP launcher at {resolved}")

    def test_manifest_in_includes_antigravity_adapter_files(self):
        manifest_in = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn("mcp_config.json", manifest_in)
        self.assertIn(".antigravity-plugin", manifest_in)

    def test_release_version_checks_antigravity_manifest(self):
        script_text = (ROOT / "scripts" / "release_version.py").read_text(encoding="utf-8")
        self.assertIn(".antigravity-plugin/plugin.json", script_text)

        # 在隔离临时目录验证 .antigravity-plugin/plugin.json 版本失配会被拒绝
        with tempfile.TemporaryDirectory(prefix="starbridge-agy-ver-") as tmp:
            tmp_root = Path(tmp)
            rel_paths = (
                "scripts/release_version.py",
                "package.json",
                ".codex-plugin/plugin.json",
                ".claude-plugin/plugin.json",
                ".antigravity-plugin/plugin.json",
                "server.json",
                "src/starbridge/__init__.py",
            )
            for rel in rel_paths:
                dst = tmp_root / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / rel, dst)

            ok = subprocess.run(
                [sys.executable, str(tmp_root / "scripts" / "release_version.py")],
                cwd=tmp_root, capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

            agy_manifest = tmp_root / ".antigravity-plugin" / "plugin.json"
            data = json.loads(agy_manifest.read_text(encoding="utf-8"))
            data["version"] = "0.0.1"
            agy_manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

            bad = subprocess.run(
                [sys.executable, str(tmp_root / "scripts" / "release_version.py")],
                cwd=tmp_root, capture_output=True, text=True, timeout=15,
            )
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn(".antigravity-plugin/plugin.json", bad.stderr)

    @unittest.skipUnless(shutil.which("agy"), "Requires agy CLI on PATH for native plugin validation")
    def test_agy_plugin_validate_repo_root_and_strict_bundle(self):
        # 1. 仓库根目录校验：0 error；仓库贡献者规则 AGENTS.md 不应作为用户插件规则加载，因此仅允许该项已知 warning。
        completed = subprocess.run(
            ["agy", "plugin", "validate", str(ROOT), "--json"],
            cwd=ROOT, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        report = json.loads(completed.stdout)
        self.assertEqual(report.get("manifest"), ".antigravity-plugin/plugin.json")
        self.assertEqual(report.get("name"), "starbridge")
        components = report.get("components", {})
        self.assertEqual(components.get("skills"), 1)
        self.assertEqual(components.get("mcpServers"), 1)
        errors = [item for item in report.get("findings", []) if item.get("severity") == "error"]
        self.assertEqual(errors, [], f"Unexpected agy errors: {errors}")
        unexpected_warnings = [
            item for item in report.get("findings", [])
            if item.get("severity") == "warning" and item.get("file") != "AGENTS.md"
        ]
        self.assertEqual(unexpected_warnings, [], f"Unexpected agy warnings: {unexpected_warnings}")

        # 2. 不含仓库根 AGENTS.md 的纯净插件包在 --strict 模式下必须 0 error、0 warning。
        with tempfile.TemporaryDirectory(prefix="starbridge-agy-strict-") as tmp:
            bundle = Path(tmp)
            shutil.copytree(ROOT / ".antigravity-plugin", bundle / ".antigravity-plugin")
            shutil.copy2(ROOT / "mcp_config.json", bundle / "mcp_config.json")
            shutil.copytree(ROOT / "skills", bundle / "skills")
            (bundle / "integrations" / "plugin").mkdir(parents=True)
            shutil.copy2(
                ROOT / "integrations" / "plugin" / "launch.py",
                bundle / "integrations" / "plugin" / "launch.py",
            )
            strict = subprocess.run(
                ["agy", "plugin", "validate", str(bundle), "--strict", "--json"],
                cwd=bundle, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(strict.returncode, 0, strict.stdout + strict.stderr)
            strict_report = json.loads(strict.stdout)
            self.assertEqual(strict_report.get("components", {}).get("skills"), 1)
            self.assertEqual(strict_report.get("components", {}).get("mcpServers"), 1)
            bad = [
                item for item in strict_report.get("findings", [])
                if item.get("severity") in ("error", "warning")
            ]
            self.assertEqual(bad, [], f"Unexpected strict agy findings: {bad}")

    def test_antigravity_local_install_stage_only(self):
        with tempfile.TemporaryDirectory(prefix="starbridge-agy-stage-") as tmp:
            out_dir = Path(tmp) / "starbridge"
            completed = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "antigravity_local_install.py"),
                    "--stage-only",
                    "--output-dir",
                    str(out_dir),
                ],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertTrue((out_dir / ".antigravity-plugin" / "plugin.json").is_file())
            self.assertTrue((out_dir / "mcp_config.json").is_file())
            self.assertTrue((out_dir / "skills" / "starbridge-starccm" / "SKILL.md").is_file())
            self.assertTrue((out_dir / "src" / "starbridge" / "helpers" / "cfd.py").is_file())
            self.assertTrue((out_dir / "integrations" / "plugin" / "launch.py").is_file())
            self.assertFalse((out_dir / "AGENTS.md").exists())
            self.assertFalse((out_dir / "outputs").exists())
            self.assertFalse((out_dir / ".git").exists())


if __name__ == "__main__":
    unittest.main()
