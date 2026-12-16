#!/usr/bin/env python3
"""
Check that the compiled CV is complete: every section heading of the template
and every publication in data/bib must show up in the PDF.

Counts the BibTeX entries itself (no bibtexparser), so that a problem in the
parser cannot hide missing publications. Needs `pdftotext` (poppler-utils).

Usage: python check_cv.py [cv_matthias.pdf]
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
TEMPLATE = ROOT / 'templates/moderncv/base.j2.typ'


def main():
    pdf = sys.argv[1] if len(sys.argv) > 1 else ROOT / 'cv_matthias.pdf'
    text = subprocess.run(['pdftotext', '-layout', str(pdf), '-'],
                          check=True, capture_output=True, encoding='utf-8').stdout
    lines = {line.strip() for line in text.splitlines()}
    problems = []

    headings = re.findall(r'^= (.+?)\s*$', TEMPLATE.read_text(encoding='utf-8'), re.M)
    if not headings:
        problems.append(f'no section headings found in {TEMPLATE}')
    for heading in headings:
        if heading not in lines:
            problems.append(f'section "{heading}" is missing')

    n_bib = 0
    for bib_file in (ROOT / 'data/bib').glob('*.bib'):
        types = re.findall(r'^\s*@(\w+)\s*\{', bib_file.read_text(encoding='utf-8'), re.M)
        n_bib += sum(t.lower() not in ('comment', 'string', 'preamble') for t in types)
    if n_bib == 0:
        problems.append('no publications found in data/bib')

    # Publications are numbered (N) ... (1) at the start of a line
    numbers = {int(n) for n in re.findall(r'^\s*\((\d+)\)', text, re.M)}
    missing = sorted(set(range(1, n_bib + 1)) - numbers)
    if missing:
        problems.append(f'{len(missing)} of {n_bib} publications are missing')

    if problems:
        print(f'CV check FAILED for {pdf}:')
        for problem in problems:
            print(f'  - {problem}')
        sys.exit(1)
    print(f'CV check OK: {len(headings)} sections, {n_bib} publications')


if __name__ == '__main__':
    main()
