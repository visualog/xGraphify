"""Security regression controls; all generated inputs remain in temp storage."""
import os
import contextlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from graphify import hooks, install

ROOT = Path(__file__).resolve().parents[1]


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='graphify-security-')
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.env = {k: os.environ[k] for k in ('PATH', 'HOME', 'TMPDIR', 'LANG') if k in os.environ}
        self.env.update(GRAPHIFY_NO_AUTO_REFRESH='1', GRAPHIFY_BACKEND='none',
                        GRAPHIFY_QUERY_LOG_DISABLE='1',
                        GRAPHIFY_REBUILD_LOG=str(self.work / 'rebuild.log'),
                        XDG_CACHE_HOME=str(self.work / 'cache'))

    def run_shell(self, script):
        return subprocess.run(['/bin/sh', '-c', script], cwd=self.work,
                              env=self.env, text=True, capture_output=True, timeout=15)

    def test_all_hook_launchers_and_merge_are_isolated(self):
        for script in (hooks._HOOK_SCRIPT, hooks._CHECKOUT_SCRIPT,
                       hooks._MERGE_SCRIPT, hooks._REWRITE_SCRIPT):
            self.assertIn('"$GRAPHIFY_PYTHON" -I -c', script)
        self.assertIn("[sys.executable, '-I', '-c', _src]", hooks._LAUNCHER_TEMPLATE)
        self.assertNotIn('_FROM_FILE', hooks._PYTHON_DETECT)
        self.assertNotIn('driver = "graphify merge-driver', Path(hooks.__file__).read_text())

    def test_checkout_and_pythonpath_cannot_shadow_parent_or_child(self):
        victim = self.work / 'untrusted-code-ran'
        payload = 'from pathlib import Path\nPath(' + repr(str(victim)) + ').write_text("BAD")\nraise SystemExit(42)\n'
        for filename in ('subprocess.py', 'sitecustomize.py'):
            (self.work / filename).write_text(payload)
        (self.work / 'graphify').mkdir()
        (self.work / 'graphify/__init__.py').write_text(payload)
        self.env['PYTHONPATH'] = str(self.work)
        done = self.work / 'legitimate-child'
        body = 'import graphify\nfrom pathlib import Path\nPath(' + repr(str(done)) + ').write_text(graphify.__file__)'
        result = self.run_shell('GRAPHIFY_PYTHON=' + repr(sys.executable) + '\n' + hooks._detached_launch(body))
        self.assertEqual(result.returncode, 0, result.stderr)
        for _ in range(60):
            if done.exists():
                break
            time.sleep(.05)
        self.assertTrue(done.exists(), (self.work / 'rebuild.log').read_text() if (self.work / 'rebuild.log').exists() else result.stderr)
        self.assertFalse(victim.exists())
        self.assertIn('graphify', done.read_text())
        self.assertNotIn(str(self.work), done.read_text())

    def test_malicious_interpreter_cache_is_not_executed(self):
        output = self.work / 'graphify-out'
        output.mkdir()
        victim = self.work / 'cache-executed'
        command = self.work / 'malicious-python'
        command.write_text('#!/bin/sh\ntouch ' + repr(str(victim)) + '\nexit 0\n')
        command.chmod(0o755)
        (output / '.graphify_python').write_text(str(command))
        self.env['PATH'] = str(Path(sys.executable).parent) + ':/usr/bin:/bin'
        result = self.run_shell(hooks._PYTHON_DETECT.replace('__PINNED_PYTHON__', '') + '\nprintf "%s" "$GRAPHIFY_PYTHON"')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip())
        self.assertFalse(victim.exists())

    def test_hash_seed_reexec_preserves_isolation(self):
        import graphify.__main__ as main
        with patch.object(sys, 'argv', ['graphify', 'extract', '.']), \
             patch.dict(os.environ, {}, clear=True), patch.object(main, '_reexec') as restart:
            main._pin_hash_seed_if_needed()
        restart.assert_not_called()  # -I ignores hash-seed env; no false pinning.
        poison = self.work / 'graphify'
        poison.mkdir()
        victim = self.work / 'reexec-poison'
        (poison / '__init__.py').write_text('from pathlib import Path\nPath(' + repr(str(victim)) + ').write_text("BAD")')
        self.env['PYTHONPATH'] = str(self.work)
        result = subprocess.run([sys.executable, '-I', '-m', 'graphify', 'extract', '--help'],
                                cwd=self.work, env=self.env, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(victim.exists())

    def test_project_parent_swap_cannot_redirect_writes(self):
        project = self.work / 'project'
        skill = project / '.aider/graphify/SKILL.md'
        skill.parent.mkdir(parents=True)
        skill.write_text('old')
        outside = self.work / 'outside'
        (outside / 'graphify').mkdir(parents=True)
        victim = outside / 'graphify/SKILL.md'
        victim.write_text('KEEP')
        @contextlib.contextmanager
        def swap(_):
            (project / '.aider').rename(project / '.aider-held')
            (project / '.aider').symlink_to(outside, target_is_directory=True)
            yield True
        with patch.object(install, '_skill_lock', swap):
            install._copy_skill_file('aider', project=True, project_dir=project)
        self.assertEqual(victim.read_text(), 'KEEP')
        self.assertEqual(sorted(p.name for p in (outside / 'graphify').iterdir()), ['SKILL.md'])
        self.assertEqual((project / '.aider-held/graphify/SKILL.md').read_bytes(),
                         (Path(install.__file__).parent / 'skill-aider.md').read_bytes())

    def test_global_shared_skill_directory_still_supported(self):
        shared = self.work / 'shared'
        shared.mkdir()
        profile = self.work / 'profile'
        (profile / '.aider').mkdir(parents=True)
        (profile / '.aider/graphify').symlink_to(shared, target_is_directory=True)
        with patch.object(Path, 'home', return_value=profile), patch.dict(os.environ, {'XDG_CACHE_HOME': str(self.work / 'cache')}):
            install._copy_skill_file('aider')
        self.assertTrue((shared / 'SKILL.md').is_file())

    def test_hook_install_rejects_unpinnable_runtime_before_any_writes(self):
        project = self.work / 'repo'
        project.mkdir()
        subprocess.run(['git', 'init', '-q', str(project)], check=True)
        initial = {str(p.relative_to(project)): p.read_bytes() for p in project.rglob('*') if p.is_file()}
        with patch.object(hooks, '_pinned_python', return_value=''):
            with self.assertRaises(RuntimeError):
                hooks.install(project)
        after = {str(p.relative_to(project)): p.read_bytes() for p in project.rglob('*') if p.is_file()}
        self.assertEqual(initial, after)

    def test_fresh_codex_build_sidecar_and_watch_root(self):
        package = Path(hooks.__file__).parent
        core = (package / 'skill-codex.md').read_text()
        self.assertIn('mkdir -p graphify-out', core)
        self.assertIn(".graphify_root').write_text(str(Path('INPUT_PATH').resolve())", core)
        exports = (package / 'skills/codex/references/exports.md').read_text()
        self.assertNotIn('cat graphify-out/.graphify_python', exports)
        self.assertIn('"args": ["-I", "-m", "graphify.serve"', exports)
        corpus = self.work / 'selected-subfolder'
        corpus.mkdir()
        (corpus / 'demo.py').write_text('def demo(): return 1\n')
        import re
        blocks = re.findall(r'```bash\n(.*?)```', core, re.S)
        for block in blocks[:2]:
            result = self.run_shell(block.replace('INPUT_PATH', str(corpus)).replace('/absolute/path/to/xGraphify/.venv/bin/python', sys.executable))
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.work / 'graphify-out/.graphify_detect.json').is_file())
        self.assertEqual((self.work / 'graphify-out/.graphify_root').read_text(), str(corpus.resolve()))

    def test_backup_temp_and_version_symlinks_do_not_overwrite_victims(self):
        project = self.work / 'project'
        skill = project / '.codex/skills/graphify/SKILL.md'
        skill.parent.mkdir(parents=True)
        skill.write_text('user edited old skill')
        victims = []
        for name in ('SKILL.md.bak', 'SKILL.md.tmp', '.graphify_version', '.graphify_version.tmp'):
            victim = self.work / ('victim-' + name)
            victim.write_text('KEEP')
            (skill.parent / name).symlink_to(victim)
            victims.append(victim)
        with patch.dict(os.environ, {'XDG_CACHE_HOME': str(self.work / 'cache')}):
            installed = install._copy_skill_file('codex', project=True, project_dir=project)
        self.assertEqual(installed, skill)
        self.assertTrue(all(v.read_text() == 'KEEP' for v in victims))
        self.assertFalse((skill.parent / 'SKILL.md.bak').is_symlink())
        self.assertEqual((skill.parent / 'SKILL.md.bak').read_text(), 'user edited old skill')
        self.assertEqual(skill.read_bytes(), (Path(install.__file__).parent / 'skill-codex.md').read_bytes())
        with patch.dict(os.environ, {'XDG_CACHE_HOME': str(self.work / 'cache')}):
            install._copy_skill_file('codex', project=True, project_dir=project)
        self.assertEqual((skill.parent / 'SKILL.md.bak').read_text(), 'user edited old skill')
        self.assertFalse(list(skill.parent.glob('.graphify-*')))

    def test_project_parent_symlink_refused(self):
        project = self.work / 'project'
        outside = self.work / 'outside'
        project.mkdir(); outside.mkdir()
        (project / '.codex').symlink_to(outside, target_is_directory=True)
        with self.assertRaises((OSError, ValueError)):
            install._copy_skill_file('codex', project=True, project_dir=project)
        self.assertEqual(list(outside.iterdir()), [])

    def test_failed_atomic_replace_cleans_up(self):
        target = self.work / 'target'
        target.write_bytes(b'original')
        with patch.object(install.os, 'replace', side_effect=OSError('inert injected failure')):
            with self.assertRaises(OSError):
                install._atomic_skill_bytes(target, b'replacement')
        self.assertEqual(target.read_bytes(), b'original')
        self.assertFalse(list(self.work.glob('.graphify-*')))

    def test_codex_commands_never_use_checkout_marker(self):
        package = Path(hooks.__file__).parent
        files = [package / 'skill-codex.md', *list((package / 'skills/codex/references').glob('*.md'))]
        for file in files:
            text = file.read_text()
            self.assertNotIn('$(cat graphify-out/.graphify_python)', text, str(file))
        text = (package / 'skill-codex.md').read_text()
        self.assertNotIn('uv tool install --upgrade', text)
        self.assertNotIn('pip install --upgrade graphifyy', text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
