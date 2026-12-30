"""验证 Phase 2 领域 Skill 规范、三端打包清单及 DSH 隔离打包装箱，不触碰用户真实配置。"""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]


class Phase2SkillAndPackagingTests(unittest.TestCase):
    def test_domain_skill_frontmatter_openai_yaml_and_core_guidance(self):
        skill_dir = ROOT / 'skills' / 'starbridge-starccm'
        skill_md = skill_dir / 'SKILL.md'
        openai_yaml = skill_dir / 'agents' / 'openai.yaml'
        self.assertTrue(skill_md.is_file())
        self.assertTrue(openai_yaml.is_file())
        self.assertFalse(skill_md.is_symlink())
        self.assertFalse(openai_yaml.is_symlink())

        text = skill_md.read_text(encoding='utf-8')
        self.assertTrue(text.startswith('---\n'))
        frontmatter = text.split('---', 2)[1]
        self.assertIn('name: starbridge-starccm', frontmatter)
        self.assertIn('disable-model-invocation: false', frontmatter)
        self.assertIn('Use when', frontmatter)
        self.assertIn('Do not use when', frontmatter)
        # 确认覆盖核心 2612 网关、辅助模块、释放与高频坑位
        for required in ('python_gateway', 'java_gateway', 'java_batch', 'helpers=["cfd"]',
                         'bulk_doubles', 'release_gateway', '<1 deg>', 'get_field_function',
                         'CREATE_NEW', 'allow_existing_autosave', 'reconcile_execution'):
            self.assertIn(required, text)

        yaml_text = openai_yaml.read_text(encoding='utf-8')
        self.assertIn('display_name:', yaml_text)
        self.assertIn('allow_implicit_invocation: true', yaml_text)
        # 冗余的最小安装测试 Skill 已移除，统一由领域 Skill starbridge-starccm 覆盖
        self.assertFalse((ROOT / 'skills' / 'starbridge-install-test').exists())

    def test_packaging_manifests_include_helpers_and_domain_skill_without_legacy_catalogs(self):
        pyproject = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
        find_cfg = pyproject['tool']['setuptools']['packages']['find']
        self.assertIn('starbridge.*', find_cfg['include'])
        pkg_data = pyproject['tool']['setuptools']['package-data']['starbridge']
        self.assertFalse(any('catalogs' in item for item in pkg_data))

        manifest = (ROOT / 'MANIFEST.in').read_text(encoding='utf-8')
        self.assertIn('recursive-include skills SKILL.md *.md *.yaml', manifest)
        self.assertNotIn('file_bridge.py', manifest)
        self.assertNotIn('tools/catalog', manifest)

        pkg = json.loads((ROOT / 'package.json').read_text(encoding='utf-8'))
        self.assertIn('skills/', pkg['files'])
        self.assertIn('src/starbridge/**/*.py', pkg['files'])
        self.assertFalse(any('catalogs' in item for item in pkg['files']))

        claude = json.loads((ROOT / '.claude-plugin' / 'plugin.json').read_text(encoding='utf-8'))
        codex = json.loads((ROOT / '.codex-plugin' / 'plugin.json').read_text(encoding='utf-8'))
        self.assertEqual(pkg['version'], claude['version'])
        self.assertEqual(pkg['version'], codex['version'])
        self.assertIn('./skills/', claude['skills'])
        self.assertEqual(codex['skills'], './skills/')

    @unittest.skipUnless(shutil.which('npm'), 'Requires npm for DSH --pack-only verification')
    def test_dsh_local_install_pack_only_includes_domain_skill_and_helpers(self):
        with tempfile.TemporaryDirectory(prefix='starbridge-dsh-pack-') as tmp:
            completed = subprocess.run(
                [sys.executable, str(ROOT / 'scripts' / 'dsh_local_install.py'),
                 '--pack-only', '--output-dir', tmp],
                cwd=ROOT, capture_output=True, text=True, timeout=60, check=True,
            )
            tarballs = list(Path(tmp).rglob('*.tgz'))
            self.assertEqual(len(tarballs), 1, completed.stdout + completed.stderr)
            with tarfile.open(tarballs[0], 'r:gz') as archive:
                names = set(archive.getnames())
            self.assertIn('package/skills/starbridge-starccm/SKILL.md', names)
            self.assertIn('package/skills/starbridge-starccm/agents/openai.yaml', names)
            self.assertFalse(any('starbridge-install-test' in name for name in names))
            self.assertFalse(any('catalogs/' in name for name in names))
            if (ROOT / 'src' / 'starbridge' / 'helpers' / 'cfd.py').is_file():
                self.assertIn('package/src/starbridge/helpers/cfd.py', names)


if __name__ == '__main__':
    unittest.main()
