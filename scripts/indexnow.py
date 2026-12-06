#!/usr/bin/env python3
"""After a deploy: tell IndexNow (Bing, Yandex, Seznam, Naver, Yep) which pages
changed, were added or were removed since the last successful ping.

Google does not use IndexNow; it reads the sitemap submitted in Search Console.
A failure here never touches the deployed site: the workflow step may fail on
its own, and the remembered hashes are only replaced after a ping is accepted.
"""
from __future__ import annotations
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import INDEXNOW_KEY, SITE_ORIGIN  # noqa: E402

ENDPOINT = 'https://api.indexnow.org/indexnow'
BATCH = 10_000  # URLs per request (IndexNow limit)


def changed_urls(new: dict[str, str], previous: dict[str, str]) -> list[str]:
    paths = sorted(p for p in new.keys() | previous.keys() if new.get(p) != previous.get(p))
    return [SITE_ORIGIN + p for p in paths]


def ping(urls: list[str]) -> None:
    host = SITE_ORIGIN.split('://', 1)[1]
    for i in range(0, len(urls), BATCH):
        body = json.dumps({'host': host, 'key': INDEXNOW_KEY, 'keyLocation': f'{SITE_ORIGIN}/{INDEXNOW_KEY}.txt',
                           'urlList': urls[i:i + BATCH]}).encode('utf-8')
        req = urllib.request.Request(ENDPOINT, data=body, method='POST',
                                     headers={'Content-Type': 'application/json; charset=utf-8'})
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                status = response.status
        except urllib.error.HTTPError as err:
            status = err.code
        # 200 = accepted; 202 = accepted while the key file is still being checked.
        if status not in (200, 202):
            raise SystemExit(f'INDEXNOW_FAILED: HTTP {status} for batch starting at {i}')
        print(f'INDEXNOW_OK: HTTP {status}, {len(urls[i:i + BATCH])} URLs')


def main() -> None:
    arg = argparse.ArgumentParser()
    arg.add_argument('--new', type=Path, required=True, help='page hashes written by build.py')
    arg.add_argument('--previous', type=Path, required=True, help='hashes from the last accepted ping; replaced on success')
    options = arg.parse_args()
    new = json.loads(options.new.read_text(encoding='utf-8'))
    previous = json.loads(options.previous.read_text(encoding='utf-8')) if options.previous.is_file() else {}
    urls = changed_urls(new, previous)
    if not urls:
        print('INDEXNOW_SKIPPED: no page text changed')
    else:
        print(f'INDEXNOW: {len(urls)} changed, new or removed pages' + ('' if previous else ' (no earlier record: all pages)'))
        ping(urls)
    options.previous.parent.mkdir(parents=True, exist_ok=True)
    options.previous.write_text(json.dumps(new, separators=(',', ':')), encoding='utf-8')


if __name__ == '__main__':
    main()
