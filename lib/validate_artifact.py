#!/usr/bin/env python3
"""Local static checks. Never extract members to disk or print their values."""
import argparse
import json
import re
import sys
import tarfile
from pathlib import PurePosixPath

BLOCK = {'.git', '.ansible', 'ansible.cfg', '.env', '.netrc', '.pypirc',
         'id_rsa', 'id_ed25519', 'id_ecdsa', 'id_dsa', 'galaxy_token',
         'vault_password', '.vault_pass', '.vault_password', '.ssh'}
PRIVATE = re.compile(rb'-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY(?: BLOCK)?-----')
SECRET = re.compile(rb'''(?im)^[ \t#;/-]*["']?(?:[\w.-]*[_.-])?(?:token|password|passwd|secret|api_key|access_key|client_secret)["']?[ \t]*[:=][ \t]*([^\r\n]+)''')
PAT = re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,}|AKIA[A-Z0-9]{16})')

def validate(path, expected=None):
    findings = set()
    roles, docs, seen = set(), set(), set()
    manifest = None
    total = 0
    with tarfile.open(path, 'r|gz') as archive:
        for n, member in enumerate(archive, 1):
            total += member.size
            if n > 20000 or total > 256*1024**2 or member.size > 32*1024**2:
                raise ValueError('archive exceeds local inspection limits')
            p = PurePosixPath(member.name)
            if p.is_absolute() or '..' in p.parts or '\\' in member.name or p in seen:
                findings.add('unsafe or duplicate path')
                continue
            seen.add(p)
            parts = [s.lower() for s in p.parts]
            if any(s in BLOCK or s.startswith('.env.') for s in parts):
                findings.add('forbidden configuration, key or local state path')
            if parts and parts[0] == 'signatures':
                findings.add('embedded signatures directory')
            if len(parts) >= 2 and parts[0] == 'roles':
                roles.add(p.parts[1])
            if member.isdir():
                continue
            if not member.isfile():
                findings.add('link or special file')
                continue
            data = archive.extractfile(member).read()
            if data.strip():
                docs.add(str(p))
            if str(p) == 'MANIFEST.json':
                manifest = json.loads(data)
            if PRIVATE.search(data) or PAT.search(data):
                findings.add('private key or access key pattern')
            for match in SECRET.finditer(data):
                value = match[1].strip().strip(b"""'\" """)
                if value and value.lower() not in (b'null', b'~', b"''", b'false') and not value.startswith((b'{{', b'#', b'!vault')):
                    findings.add('possible literal credential assignment')
    if not isinstance(manifest, dict) or not isinstance(manifest.get('collection_info'), dict):
        findings.add('missing or malformed collection manifest')
    else:
        info = manifest['collection_info']
        if expected and [info.get(k) for k in ('namespace','name','version')] != expected:
            findings.add('collection identity or version mismatch')
        if info.get('readme') not in docs:
            findings.add('collection README missing or blank')
    for role in roles:
        if 'roles/' + role + '/README.md' not in docs:
            findings.add('role README missing or blank')
    return findings

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive')
    parser.add_argument('--expect', nargs=3, metavar=('NAMESPACE','NAME','VERSION'))
    args = parser.parse_args()
    try:
        failures = validate(args.archive, args.expect)
    except Exception as exc:
        sys.exit('BLOCK: unable to inspect archive (' + type(exc).__name__ + ')')
    for issue in sorted(failures):
        print('BLOCK:', issue, file=sys.stderr)
    if failures:
        sys.exit(1)
    print('PASS: collection packaging checks')
