#!/usr/bin/env python3
"""Insert the Apple Smart App Banner in the deployed homepage only."""
import argparse
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path
from html.parser import HTMLParser

TAG = b'<meta name="apple-itunes-app" content="app-id=6821683923"/>'

class BannerParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_head = False
        self.banners = []
    def handle_starttag(self, tag, attrs):
        if tag == 'head':
            self.in_head = True
        if tag == 'meta' and self.in_head:
            a = dict(attrs)
            if (a.get('name') or '').lower() == 'apple-itunes-app':
                self.banners.append(a.get('content'))
    def handle_endtag(self, tag):
        if tag == 'head':
            self.in_head = False

def banners(data):
    parser = BannerParser()
    parser.feed(data.decode('utf-8'))
    return parser.banners

def patch(data):
    existing = banners(data)
    if existing == ['app-id=6821683923']:
        return data
    if existing:
        raise ValueError('Existing Smart App Banner differs; no change made.')
    if b'id6821683923' not in data or b'derdiedasdie' not in data:
        raise ValueError('Not the expected derdiedasdie homepage.')
    if len(re.findall(rb'</head\s*>', data, re.I)) != 1:
        raise ValueError('Expected exactly one closing head tag.')
    newline = b'\r\n' if b'\r\n' in data else b'\n'
    updated = re.sub(rb'</head\s*>', lambda m: TAG + newline + m.group(0), data, count=1, flags=re.I)
    if banners(updated) != ['app-id=6821683923']:
        raise ValueError('Smart App Banner validation failed.')
    return updated

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--path', type=Path, default=Path('/var/www/derdiedasdie/index.html'))
    ap.add_argument('--backup-dir', type=Path, default=Path('/var/backups'))
    args = ap.parse_args()
    path = args.path
    if path.is_symlink() or not path.is_file():
        raise SystemExit('Homepage is not a regular file; no change made.')
    before = path.read_bytes()
    try:
        after = patch(before)
    except (ValueError, UnicodeError) as e:
        raise SystemExit(str(e))
    if after == before:
        print('Smart App Banner already present; no change needed.')
        return
    metadata = path.stat()
    fd, backup = tempfile.mkstemp(prefix='derdiedasdie-index.', suffix='.html', dir=args.backup_dir)
    os.close(fd)
    shutil.copyfile(path, backup)
    os.chmod(backup, 0o600)
    fd, tmp = tempfile.mkstemp(prefix='.smart-banner-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(after)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, stat.S_IMODE(metadata.st_mode))
        if os.geteuid() == 0:
            os.chown(tmp, metadata.st_uid, metadata.st_gid)
        if path.read_bytes() != before:
            raise SystemExit('Homepage changed while preparing patch; no change made.')
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    if path.read_bytes() != after:
        raise SystemExit(f'Unexpected readback; see backup: {backup}')
    print('Smart App Banner installed. No server restart required.')
    print(f'Backup: {backup}')

if __name__ == '__main__':
    main()
