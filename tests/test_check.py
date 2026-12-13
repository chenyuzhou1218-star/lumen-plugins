"""The checks themselves: every plugin in plugins/ passes, each planted mistake in tests/bad/ is caught for its own reason,
and the index lists only what passed, with the sha256 of each file."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import check  # noqa: E402

WHY = {
    'net-undeclared': 'uses network without declaring it',
    'deletes-elsewhere': 'deletes (shutil.rmtree) a path not built from its output folder',
    'runs-programs': 'uses programs without declaring it',
    'uses-eval': 'calls eval()',
    'sample-outside': 'inside its own folder',
    'changes-undeclared': 'declare change-files',
    'hangs': 'did not finish',
    'wrong-id': 'is not the manifest id',
    'overwrites-input': 'changed its input files without changes=True',
}


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(check, 'TIME_LIMIT', 8)


@pytest.mark.parametrize('folder', sorted(p.name for p in (ROOT / 'plugins').iterdir() if p.is_dir()))
def test_every_published_plugin_passes(folder):
    report = check.check(ROOT / 'plugins' / folder)
    assert report['ok'], report['errors']
    assert report['sample'] and report['sample'][0]['lines']


@pytest.mark.parametrize('folder', sorted(WHY))
def test_each_planted_mistake_is_caught(folder):
    report = check.check(ROOT / 'tests' / 'bad' / folder)
    assert not report['ok'] and any(WHY[folder] in e for e in report['errors']), report['errors']


def test_cleaning_up_its_own_output_is_allowed():
    assert check.check(ROOT / 'tests' / 'good' / 'deletes-own-output')['ok']


def test_the_index_lists_what_passed_with_hashes(tmp_path):
    assert check.main(['--export', str(tmp_path)]) == 0
    index = json.loads((tmp_path / 'index.json').read_text(encoding='utf-8'))
    assert {p['id'] for p in index['plugins']} == {p.name for p in (ROOT / 'plugins').iterdir() if p.is_dir()}
    for p in index['plugins']:
        f = p['files']['plugin.py']
        assert hashlib.sha256((tmp_path / f['path']).read_bytes()).hexdigest() == f['sha256']
        assert p['checks']['passed'] and set(p['permissions']) <= set(index['permissions'])
