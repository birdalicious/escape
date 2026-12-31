#!/usr/bin/env python3
"""Catches GDScript one-liner traps: `else` binding to an inner `if`, dead code after return/break/continue, loop steps swallowed by an inner `if`."""
import re, sys, pathlib
bad = 0
for f in (map(pathlib.Path, sys.argv[1:]) if len(sys.argv) > 1 else sorted(pathlib.Path('.').glob('[st][re]*/**/*.gd'))):
    lines = f.read_text().split('\n')
    for i, l in enumerate(lines):
        s = l.lstrip('\t'); ind = len(l) - len(s)
        q = re.sub(r'"(\\.|[^"\\])*"', '""', s); q = re.sub(r'#.*', '', q)
        if re.search(r'\S.*\s(else|elif\b.*):(\s|$)', q) and re.search(r'\belse:|\belif\b', q[1:]): print(f"{f}:{i+1}: if/else on one line: {s[:120]}"); bad += 1
        z = q
        while re.search(r'\([^()]*\)', z): z = re.sub(r'\([^()]*\)', '', z)          # lambdas and calls out of the way
        if 'func' not in z and re.search(r'(^|[:;]\s*)(return\b[^;]*|break|continue)\s*;\s*\S', z): print(f"{f}:{i+1}: code after return/break/continue on one line never runs: {s[:140]}"); bad += 1
        m = re.search(r'(^|[:;]\s*)while\b[^:]*:\s(.*)$', z)
        if m and re.search(r'\bif\b[^;]*:[^;]*;\s*\S', m.group(2)) and 'WHILE_OK' not in l: print(f"{f}:{i+1}: statements after an inner `if` inside a one-line while belong to that if: {s[:150]}"); bad += 1
        if not re.match(r'(else\b|elif\b)', s): continue
        j = i - 1
        while j >= 0 and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip('\t')) > ind or lines[j].strip().startswith('#')): j -= 1
        if j < 0 or j != i - 1 and any(len(x) - len(x.lstrip('\t')) > ind for x in lines[j+1:i] if x.strip()): continue
        p = re.sub(r'"(\\.|[^"\\])*"', '""', lines[j].strip()); p = re.sub(r'#.*', '', p)
        # nested statement-level if/for/while after the first colon or a semicolon
        body = re.search(r':\s(.*)$', p)
        if body and re.search(r'(^|;\s*|:\s+)if\b', body.group(1)):
            print(f"{f}:{i+1}: {s[:60]}   <- binds to the inner statement of: {p[:150]}"); bad += 1
print("lint:", bad, "problems")
sys.exit(1 if bad else 0)
