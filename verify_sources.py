#!/usr/bin/env python3
"""Verify a ShellCrate source edition and optionally extract its original inputs."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent
BUILD_COMMANDS = ('axel', 'mc', 'zsh', 'rsync-ssh', '7zz', 'bsdtar', 'bsdcpio', 'bsdcat', 'bsdunzip',
                  'llama-simple', 'llama-simple-chat', 'llama-gguf-hash', 'whisper-cli', 'whisper-bench')


def safe_path(name):
    path = PurePosixPath(name)
    if not path.parts or '\x00' in name or path.is_absolute() or '..' in path.parts or path.as_posix() != name or '\\' in name:
        raise ValueError('Unexpected path in source index ' + repr(name))
    return path


def hash_file(path):
    with path.open('rb') as stream:
        return hash_stream(stream)


def hash_stream(stream, output=None):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        h.update(block)
        if output is not None:
            output.write(block)
    return h.hexdigest()


def dependencies(lock, entry):
    required = set(entry['sourceBuild']['dependencies'])
    for dep in reversed(lock['buildDependencies']):
        if dep['id'] in required:
            required.update(dep.get('dependencies', []))
    selected = [t for t in lock['buildDependencies'] if t['id'] in required]
    if {t['id'] for t in selected} != required:
        raise ValueError('Missing build dependency for ' + entry['id'])
    return selected


def link_files(index, formula, command):
    files = index['linkInputs'][formula]
    if formula == 'openssl@4' and command != 'axel':
        # MC and OpenSSH use only libcrypto. Do not require a matching
        # libssl archive when their users substitute their own OpenSSL.
        return {name: sha for name, sha in files.items() if name != 'lib/libssl.a'}
    return files


def build_hashes(dist, index, command):
    lock = json.loads((dist / 'build/Tools/index.json').read_text())
    entry = next(t for t in lock['tools'] if t['id'] == command and t.get('sourceBuild'))
    hashes = {entry['sha256']}
    hashes.update(t['sha256'] for t in dependencies(lock, entry))
    for formula in entry['sourceBuild'].get('staticBottles', []):
        hashes.update(link_files(index, formula, command).values())
    return hashes


def verify_references(dist, index, digests):
    formulae = index['formulae']
    packages = json.loads((dist / 'packages.json').read_text())
    lock = json.loads((dist / 'build/Tools/index.json').read_text())
    locked = {tool['id']: tool for tool in lock['tools']}
    if {name for name, t in locked.items() if 'sourceBuild' in t} != set(BUILD_COMMANDS):
        raise ValueError('Rebuild command list differs from the source recipes')
    static = {name for t in locked.values() for name in t.get('sourceBuild', {}).get('staticBottles', [])}
    if static != index['linkInputs'].keys() or not static <= formulae.keys():
        raise ValueError('Static dependencies differ from the link inputs or recipes')
    if len(packages) != len(locked) or {p['id']: p['version'] for p in packages} != {
        name: tool['version'] for name, tool in locked.items()
    }:
        raise ValueError('Package list differs from the build lock')
    needed = {p['source'] for p in packages} | {p['sha256'] for p in lock['buildDependencies']}
    for package in packages:
        tool = locked[package['id']]
        formula = tool.get('homebrew', {}).get('formula')
        if package.get('formula') != formula or package.get('transportFor') != tool.get('transportFor'):
            raise ValueError('Wrong package or private transport association for ' + package['id'])
        if formula and (package['source'] != formulae[formula]['source'] or formula not in package['components']
                        or not set(package['components']) <= formulae.keys()):
            raise ValueError('Incomplete source record for ' + package['id'])
        if not formula and (package['source'] != tool['sha256'] or package['build'] != tool['sourceBuild']):
            raise ValueError('Wrong source or build recipe for ' + package['id'])
        for patch in package.get('build', {}).get('patches', []):
            if index['files'].get('build/' + patch['path']) != patch['sha256']:
                raise ValueError('Build patch differs from its lock')
    for name, formula in formulae.items():
        if formula['recipe'] not in index['files'] or formula['bottleSHA256'] != lock['homebrewBottles'][name]['sha256']:
            raise ValueError('Incomplete build recipe for ' + name)
        needed.add(formula['source'])
        needed.update(formula['resources'].values())
        for patch in formula['patches']:
            actual = index['files'][patch['file']]
            if not patch.get('inline'):
                if actual != patch['sha256']:
                    raise ValueError('Patch differs from its source archive')
                needed.add(actual)
    if not {'lib/libssl.a', 'lib/libcrypto.a'} <= index['linkInputs']['openssl@4'].keys():
        raise ValueError('Missing static OpenSSL libraries for Axel')
    if 'data/cacert.pem' not in index['files'] or 'ca-certificates' not in formulae:
        raise ValueError('Missing CA bundle or source recipe for Axel')
    for files in index['linkInputs'].values():
        if not any(name.startswith('lib/') and name.endswith('.a') for name in files):
            raise ValueError('Static link kit is missing a library')
        for name in files:
            safe_path(name)
        needed.update(files.values())
    haskell = json.loads((dist / 'build/Tools/haskell-sources.json').read_text())
    needed.update(p['sha256'] for p in haskell['packages'].values())
    needed.update(r['sha256'] for p in haskell['packages'].values() for r in p.get('cabalRevisions', []))
    go = json.loads((dist / 'build/Tools/go-notices.json').read_text())
    needed.update(p['sha256'] for p in go.values() if p['kind'] == 'module')
    rust = json.loads((dist / 'build/Tools/rust-notices.json').read_text())
    needed.update(p['sha256'] for p in rust.values())
    swift = json.loads((dist / 'build/Tools/swift-notices.json').read_text())
    needed.update(p['sha256'] for p in swift.values())
    runtimes = json.loads((dist / 'build/Tools/source-runtime-inputs.json').read_text())
    needed.update(p['sha256'] for releases in runtimes.values() for p in releases.values())
    if not needed <= digests:
        raise ValueError('A package or build input is missing its corresponding source')
    notice_index = json.loads((dist / 'licenses/ToolLicenses.json').read_text())
    if {t['id']: t['version'] for t in notice_index['tools']} != {
        name: t['version'] for name, t in locked.items() if not t.get('transportFor')
    }:
        raise ValueError('License inventory differs from the packaged tools')
    if notice_index['noticeSHA256'] != index['files']['licenses/ThirdPartyNotices.txt']:
        raise ValueError('Notices and license index differ')
    notices = (dist / 'licenses/ThirdPartyNotices.txt').read_bytes()
    for tool in notice_index['tools']:
        if not any(c['primary'] for c in tool['components']):
            raise ValueError('Missing primary license for ' + tool['id'])
        patches = {Path(p['path']).name: p['sha256']
                   for p in locked[tool['id']].get('sourceBuild', {}).get('patches', [])}
        for component in tool['components']:
            if not component['notices']:
                raise ValueError('Missing notices for ' + component['id'])
            for notice in component['notices']:
                start, count = notice['offset'], notice['byteCount']
                if start < 0 or count <= 0 or start + count > len(notices):
                    raise ValueError('Invalid notice range for ' + component['id'])
                body = notices[start:start + count]
                if not body.strip():
                    raise ValueError('Empty notice for ' + component['id'])
                if notice['name'] in patches and patches.pop(notice['name']) != hashlib.sha256(body).hexdigest():
                    raise ValueError('Published patch differs from the notice for ' + tool['id'])
        if patches:
            raise ValueError('Missing patch in the notices for ' + tool['id'])


def verify(dist, assets=None, extract=None, command=None):
    index = json.loads((dist / 'source-index.json').read_text())
    if index['schemaVersion'] != 1 or not re.fullmatch(r'sources-[0-9a-f]{20}', index['edition']):
        raise ValueError('Unsupported source edition')
    assets = assets or ROOT / 'release-assets' / index['edition']
    for name, sha in index['files'].items():
        path = dist / safe_path(name)
        if path.resolve() != path.absolute() or hash_file(path) != sha:
            raise ValueError('Source documentation or recipe differs at ' + name)
    by_pack = {}
    entries = {}
    for row in index['sources']:
        name = row['path']
        safe_path(name)
        if name in entries or not re.fullmatch(r'[0-9a-f]{64}', row['sha256']):
            raise ValueError('Invalid or duplicate source member ' + name)
        entries[name] = row
        by_pack.setdefault(row['archive'], set()).add(name)
    archives = {r['name'] for r in index['archives']}
    if len(archives) != len(index['archives']) or archives != set(by_pack):
        raise ValueError('Source archives and member index disagree')
    verify_references(dist, index, {r['sha256'] for r in entries.values()})
    chosen = build_hashes(dist, index, command) if command else None
    if chosen is not None and not chosen <= {r['sha256'] for r in entries.values()}:
        raise ValueError('Build inputs missing from index')
    if extract and (extract.exists() or extract.is_symlink()):
        raise ValueError('Choose a new directory for extracted sources')
    target_parent = extract.parent if extract else None
    with tempfile.TemporaryDirectory(dir=target_parent) as temp:
        staging = Path(temp) / 'materials'
        if extract:
            staging.mkdir()
        for archive in index['archives']:
            name = archive['name']
            if not re.fullmatch(r'[a-z-]+-[0-9]+\.tar', name):
                raise ValueError('Unexpected archive name ' + name)
            expected = by_pack[name]
            if chosen is not None and not any(entries[m]['sha256'] in chosen for m in expected):
                continue
            path = assets / name
            if path.stat().st_size != archive['bytes'] or hash_file(path) != archive['sha256']:
                raise ValueError('Archive checksum mismatch for ' + name)
            seen = set()
            with tarfile.open(path, mode='r|') as tar:
                for member in tar:
                    if member.name not in expected or member.name in seen or not member.isfile():
                        raise ValueError('Unexpected archive member in ' + name)
                    seen.add(member.name)
                    row = entries[member.name]
                    if member.size != row['bytes']:
                        raise ValueError('Source size mismatch for ' + member.name)
                    with tar.extractfile(member) as stream:
                        if extract and (chosen is None or row['sha256'] in chosen):
                            dest = staging / safe_path(member.name)
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            with dest.open('xb') as output:
                                sha = hash_stream(stream, output)
                        else:
                            sha = hash_stream(stream)
                    if sha != row['sha256']:
                        raise ValueError('Source checksum mismatch for ' + member.name)
                if seen != expected:
                    raise ValueError('Missing sources from ' + name)
        if extract:
            staging.rename(extract)
    print('Verified ' + index['edition'] + (' for ' + command if command else
          ' with ' + str(len(entries)) + ' inputs in ' + str(len(archives)) + ' archives'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--distribution', type=Path, default=ROOT / 'distribution')
    parser.add_argument('--assets', type=Path, help='Directory containing the downloaded .tar files')
    parser.add_argument('--extract', type=Path, help='Write original archives and link inputs to a new directory')
    parser.add_argument('--for-build', choices=BUILD_COMMANDS, help='Verify only the archives required for this build')
    args = parser.parse_args()
    try:
        verify(args.distribution.resolve(), args.assets, args.extract, args.for_build)
    except (OSError, ValueError, KeyError, tarfile.TarError) as e:
        parser.exit(1, str(e) + '\n')
