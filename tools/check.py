"""Checks every plugin in plugins/ and builds the market's index.json. The same script runs on a developer's computer and in
GitHub Actions on each pull request; only what passes goes into the index.

    python tools/check.py                    check every plugin
    python tools/check.py plugins/md-toc     check one
    python tools/check.py --index            check, then write index.json (passing plugins only)
    python tools/check.py --export DIR       check, then write index.json and the plugins' files into DIR (a site's market/)

For each plugin folder:
  1. manifest.json: id, name, description, author, version (1.2.3), permissions from PERMISSIONS; the id is the folder's name.
  2. plugin.py read without running it: what it imports and calls. Network use and running other programs must be declared;
     deleting files is allowed only on paths built from the action's own output folder (`out`); eval, exec, ctypes and the like
     are refused. This is a first look, not a proof: a person reviews every pull request before it is merged.
  3. plugin.py run in a separate process: it loads, its PLUGIN is right, and every action runs on its own sample, made inside the
     sample's own folder. An action with changes=True must declare change-files, and the other way round.
The last line printed is one JSON object: {"ok", "plugins": [{"id", "ok", "errors", "warnings", ...}]}.
"""
from __future__ import annotations

import argparse
import ast
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / 'sdk'
CHECKER = '1'
PERMISSIONS = {
    'read-files': 'reads files or folders the user picks',
    'change-files': "renames, moves or changes the user's own files (the window asks before each run)",
    'network': 'uses the internet',
    'programs': 'starts other programs on the computer',
}
ID_RE = re.compile(r'[a-z0-9][a-z0-9_-]{0,39}')
VERSION_RE = re.compile(r'\d+\.\d+\.\d+')
ALLOWED_FILES = {'plugin.py', 'manifest.json', 'screenshot.png', 'README.md'}
MAX_BYTES = 200_000
TIME_LIMIT = int(os.environ.get('PLUGIN_CHECK_SECONDS') or 120)

NETWORK_MODULES = {'socket', 'ssl', 'urllib', 'http', 'requests', 'httpx', 'aiohttp', 'ftplib', 'smtplib', 'poplib', 'imaplib',
                   'telnetlib', 'websocket', 'websockets', 'xmlrpc', 'asyncio.open_connection'}
PROGRAM_MODULES = {'subprocess', 'multiprocessing', 'pty'}
PROGRAM_CALLS = {'os.system', 'os.popen', 'os.startfile', 'os.posix_spawn', 'os.posix_spawnp'}
PROGRAM_PREFIXES = ('os.exec', 'os.spawn')
REFUSED_MODULES = {'ctypes', 'importlib', 'marshal', 'pickle', 'winreg', '_winapi', 'code', 'codeop'}
REFUSED_CALLS = {'eval', 'exec', 'compile', '__import__', 'globals', 'breakpoint'}
DELETE_CALLS = {'os.remove', 'os.unlink', 'os.rmdir', 'os.removedirs', 'shutil.rmtree'}
DELETE_METHODS = {'unlink', 'rmdir'}
CHANGE_CALLS = {'os.rename', 'os.replace', 'shutil.move', 'os.renames'}
CHANGE_METHODS = {'rename', 'replace'}


def _dotted(node) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        inner = _dotted(node.value)
        return f'{inner}.{node.attr}' if inner else node.attr
    return ''


def _mentions_out(node) -> bool:
    return any(isinstance(n, ast.Name) and n.id == 'out' for n in ast.walk(node))


def scan(source: str) -> dict:
    """What plugin.py would do, read without running it: {"needs": {permission: [why]}, "refused": [why]}."""
    tree = ast.parse(source)
    needs: dict = {}
    refused = []
    aliases = {}

    def need(permission: str, why: str, line: int) -> None:
        needs.setdefault(permission, []).append(f'line {line}: {why}')

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or '']
            for a in node.names:
                full = a.name if isinstance(node, ast.Import) else f'{node.module}.{a.name}'
                aliases[a.asname or a.name.split('.')[0]] = full if isinstance(node, ast.ImportFrom) else a.name.split('.')[0]
            for name in names:
                root = name.split('.')[0]
                if root in REFUSED_MODULES:
                    refused.append(f'line {node.lineno}: imports {root}')
                if root in NETWORK_MODULES:
                    need('network', f'imports {name}', node.lineno)
                if root in PROGRAM_MODULES:
                    need('programs', f'imports {name}', node.lineno)
        elif isinstance(node, ast.Call):
            name = _dotted(node.func)
            head = name.split('.')[0]
            if head in aliases and isinstance(node.func, (ast.Name, ast.Attribute)):
                name = aliases[head] + name[len(head):]   # from os import remove -> os.remove
            if name in REFUSED_CALLS:
                refused.append(f'line {node.lineno}: calls {name}()')
            elif name in PROGRAM_CALLS or name.startswith(PROGRAM_PREFIXES):
                need('programs', f'calls {name}()', node.lineno)
            elif name in DELETE_CALLS or (isinstance(node.func, ast.Attribute) and node.func.attr in DELETE_METHODS):
                if not _mentions_out(node):
                    refused.append(f'line {node.lineno}: deletes ({name or node.func.attr}) a path not built from its output folder `out`')
            elif name in CHANGE_CALLS or (isinstance(node.func, ast.Attribute) and node.func.attr in CHANGE_METHODS and len(node.args) == 1):
                # Path.rename(target) and Path.replace(target) take one argument; a string's replace(a, b) takes two
                if not _mentions_out(node):
                    need('change-files', f'calls {name or node.func.attr}()', node.lineno)
    return {'needs': needs, 'refused': refused}


def check_manifest(folder: Path) -> tuple[dict, list]:
    errors = []
    try:
        m = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        return {}, [f'manifest.json: {e}']
    for key in ('id', 'name', 'description', 'author', 'version', 'permissions'):
        if not m.get(key) and key != 'permissions':
            errors.append(f'manifest.json needs {key}')
    if m.get('id') != folder.name:
        errors.append(f'manifest id {m.get("id")!r} must be the folder name {folder.name!r}')
    if not ID_RE.fullmatch(str(m.get('id', ''))):
        errors.append('id: lowercase letters, digits, - and _, at most 40')
    if not VERSION_RE.fullmatch(str(m.get('version', ''))):
        errors.append('version must look like 1.2.3')
    if not isinstance(m.get('permissions'), list) or any(p not in PERMISSIONS for p in m.get('permissions') or []):
        errors.append(f'permissions: a list from {", ".join(PERMISSIONS)}')
    if len(str(m.get('description', ''))) > 300:
        errors.append('description: at most 300 characters')
    for name in (p.name for p in folder.iterdir()):
        if name not in ALLOWED_FILES and name != '__pycache__':
            errors.append(f'{name}: a plugin folder holds only {", ".join(sorted(ALLOWED_FILES))}')
    return m, errors


def run_sample(plugin: Path, out: Path) -> dict:
    """In a process of its own, with sdk/ first on the path, so that a plugin that hangs or exits is reported, not obeyed."""
    try:
        res = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--run', str(plugin), '--out', str(out)], capture_output=True,
                             timeout=TIME_LIMIT, env={**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONDONTWRITEBYTECODE': '1'})
    except subprocess.TimeoutExpired:
        return {'ok': False, 'error': f'did not finish in {TIME_LIMIT} s'}
    for line in reversed(res.stdout.decode('utf-8', 'replace').splitlines()):
        try:
            return json.loads(line)
        except ValueError:
            continue
    return {'ok': False, 'error': (res.stderr.decode('utf-8', 'replace').strip() or 'no answer')[-800:]}


def _snapshot(action, values: dict) -> dict:
    """The sample's input files (its file and folder fields) by content, to see that an action that says it changes nothing
    changed nothing (2026-12-13: md-toc wrote its new file over the source when out was the source's folder)."""
    import hashlib as _h

    seen = {}
    for f in action.fields:
        value = values.get(f.key)
        if f.kind not in ('file', 'folder') or not value:
            continue
        root = Path(str(value))
        for p in ([root] if root.is_file() else sorted(root.rglob('*')) if root.is_dir() else []):
            if p.is_file():
                seen[str(p)] = _h.sha256(p.read_bytes()).hexdigest()
    return seen


def _run_here(plugin: Path, base: Path) -> dict:
    """--run: load plugin.py and run every action on its sample (the same rules as `codetools try`)."""
    import importlib.util
    import traceback

    sys.path.insert(0, str(SDK))
    import kit

    spec = importlib.util.spec_from_file_location('market_plugin', plugin)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except BaseException as e:  # noqa: BLE001
        return {'ok': False, 'error': f'does not load: {type(e).__name__}: {e}'}
    p = getattr(module, 'PLUGIN', None)
    if not isinstance(p, kit.Plugin) or not p.actions:
        return {'ok': False, 'error': 'PLUGIN = Plugin(...) with at least one Action is needed'}
    results, bad = [], []
    for action in p.actions:
        out = base / action.key
        out.mkdir(parents=True, exist_ok=True)
        entry = {'action': action.key, 'label': action.label, 'changes': action.changes}
        try:
            sample = dict(action.sample)
            setup = sample.pop('_setup', None)
            if setup:
                sample.update(setup(out))
            if action.changes and not setup:
                raise kit.Stop('an action with changes=True needs a _setup that makes its own sample files')
            for f in action.fields:
                value = sample.get(f.key, f.value)
                if f.kind in ('file', 'folder') and value not in (None, ''):
                    try:
                        Path(str(value)).resolve().relative_to(out.resolve())
                    except ValueError as e:
                        raise kit.Stop(f'sample {f.key} = {value}: a sample makes its files with _setup inside its own folder') from e
            values = {f.key: f.value for f in action.fields}
            values.update(sample)
            before = _snapshot(action, values)
            res = action.run(values, out)
            if not action.changes and _snapshot(action, values) != before:
                raise kit.Stop('it changed its input files without changes=True (only new files, in a new name, may be written)')
            missing = [x for x in [*res.get('files', []), *res.get('pictures', [])] if not Path(x).exists()]
            entry.update({'ok': bool(res.get('ok')) and not missing, 'lines': res.get('lines', [])[:6], 'table': (res.get('table') or [])[:7],
                          'warnings': res.get('warnings', [])[:4]})
            if missing:
                entry['error'] = f'files it said it made are missing: {missing}'
        except Exception as e:  # noqa: BLE001
            line = next((f.lineno for f in reversed(traceback.extract_tb(e.__traceback__)) if Path(f.filename).resolve() == plugin.resolve()), None)
            entry.update({'ok': False, 'error': (f'line {line}: ' if line else '') + f'{type(e).__name__}: {e}'})
        if not entry['ok']:
            bad.append(f"{action.key}: {entry.get('error', 'not ok')}")
        results.append(entry)
    return {'ok': not bad, 'id': p.id, 'name': p.name, 'actions': results, 'changes': any(a.changes for a in p.actions), **({'error': '; '.join(bad)} if bad else {})}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(folder: Path) -> dict:
    report = {'id': folder.name, 'errors': [], 'warnings': []}
    manifest, errors = check_manifest(folder)
    report['errors'] += errors
    plugin = folder / 'plugin.py'
    if not plugin.is_file():
        report['errors'].append('plugin.py is missing')
        return {**report, 'ok': False}
    if plugin.stat().st_size > MAX_BYTES:
        report['errors'].append(f'plugin.py is over {MAX_BYTES // 1000} KB')
    try:
        found = scan(plugin.read_text(encoding='utf-8'))
    except SyntaxError as e:
        report['errors'].append(f'plugin.py line {e.lineno}: {e.msg}')
        return {**report, 'ok': False}
    report['errors'] += found['refused']
    declared = set(manifest.get('permissions') or [])
    for permission, why in found['needs'].items():
        if permission not in declared:
            report['errors'].append(f'uses {permission} without declaring it ({"; ".join(why[:3])})')
    for permission in declared - set(found['needs']) - {'read-files', 'change-files'}:
        report['warnings'].append(f'declares {permission} but no use of it was found')
    with tempfile.TemporaryDirectory(prefix='lumen-plugin-check-') as tmp:
        ran = run_sample(plugin, Path(tmp))
    if not ran.get('ok'):
        report['errors'].append(f'sample run: {ran.get("error")}')
    else:
        if ran['id'] != manifest.get('id'):
            report['errors'].append(f'PLUGIN id {ran["id"]!r} is not the manifest id {manifest.get("id")!r}')
        if ran['changes'] and 'change-files' not in declared:
            report['errors'].append('an action has changes=True: declare change-files')
        if 'change-files' in declared and not ran['changes']:
            report['errors'].append('change-files is declared but no action has changes=True (the window would not ask)')
    report['sample'] = [{k: a.get(k) for k in ('label', 'lines', 'table', 'warnings')} for a in ran.get('actions') or []][:3]
    report['actions'] = [a['label'] for a in ran.get('actions') or []]
    report['manifest'] = manifest
    report['ok'] = not report['errors']
    return report


def entry(folder: Path, report: dict) -> dict:
    m = report['manifest']
    files = {'plugin.py': {'sha256': sha256(folder / 'plugin.py'), 'size': (folder / 'plugin.py').stat().st_size, 'path': f'plugins/{folder.name}/plugin.py'}}
    out = {k: m[k] for k in ('id', 'name', 'description', 'author', 'version', 'permissions') if k in m}
    out.update({k: m[k] for k in ('license', 'names', 'descriptions', 'homepage') if m.get(k)})
    out.update({'actions': report['actions'], 'sample': report['sample'], 'files': files,
                'checks': {'passed': True, 'checker': CHECKER, 'date': date.today().isoformat()}})
    if (folder / 'screenshot.png').is_file():
        out['screenshot'] = {'path': f'plugins/{folder.name}/screenshot.png', 'sha256': sha256(folder / 'screenshot.png')}
    return out


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(prog='check')
    p.add_argument('folders', nargs='*')
    p.add_argument('--index', action='store_true')
    p.add_argument('--export')
    p.add_argument('--run')
    p.add_argument('--out')
    a = p.parse_args(argv)
    if a.run:
        print(json.dumps(_run_here(Path(a.run).resolve(), Path(a.out)), ensure_ascii=False, default=str))
        return 0
    folders = [Path(f).resolve() for f in a.folders] or sorted(d for d in (ROOT / 'plugins').iterdir() if d.is_dir())
    reports = []
    for folder in folders:
        r = check(folder)
        reports.append(r)
        mark = 'ok  ' if r['ok'] else 'FAIL'
        print(f'{mark} {folder.name}', *[f'\n     - {e}' for e in r['errors']], *[f'\n     ~ {w}' for w in r['warnings']], file=sys.stderr)
    passed = [(f, r) for f, r in zip(folders, reports) if r['ok']]
    if a.index or a.export:
        index = {'format': 1, 'name': 'Lumen plugins', 'updated': date.today().isoformat(),
                 'permissions': PERMISSIONS, 'plugins': [entry(f, r) for f, r in passed]}
        target = Path(a.export) if a.export else ROOT
        target.mkdir(parents=True, exist_ok=True)
        (target / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
        if a.export:
            for f, _r in passed:
                dest = target / 'plugins' / f.name
                dest.mkdir(parents=True, exist_ok=True)
                for name in ('plugin.py', 'screenshot.png'):
                    if (f / name).is_file():
                        shutil.copyfile(f / name, dest / name)
    print(json.dumps({'ok': all(r['ok'] for r in reports), 'plugins': [{k: r.get(k) for k in ('id', 'ok', 'errors', 'warnings')} for r in reports]},
                     ensure_ascii=False))
    return 0 if all(r['ok'] for r in reports) else 1


if __name__ == '__main__':
    sys.exit(main())
