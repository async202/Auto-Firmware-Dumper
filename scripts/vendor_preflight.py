#!/usr/bin/env python3
"""Validate generated proprietary file list against the extracted firmware.

Only modifies the generated proprietary-files.txt, never the firmware.
"""
import json
import re
import sys
from pathlib import Path

if len(sys.argv) != 5:
    raise SystemExit('usage: preflight.py LIST DUMP REPORT_JSON skip|strict')
list_path, dump_path, report_path = map(Path, sys.argv[1:4])
policy = sys.argv[4]
if policy not in ('skip', 'strict'):
    raise SystemExit('::error::VENDOR_MISSING_BLOBS_POLICY must be skip or strict')
partitions = ('system', 'system_ext', 'product', 'vendor', 'odm', 'vendor_dlkm', 'odm_dlkm', 'system_dlkm', 'product_dlkm')
# These are subdirectories of /system, not independent Android partitions.
system_subdirs = {'etc', 'lib', 'lib64', 'bin', 'app', 'priv-app', 'framework', 'usr', 'fonts', 'media', 'xbin', 'overlay'}
original = list_path.read_text(encoding='utf-8')
backup = list_path.with_name('proprietary-files.generated-original.txt')
backup.write_text(original, encoding='utf-8')
pattern = re.compile(r'^(-?)([^;:|\s]+)(.*)$')

def parts(line):
    stripped = line.strip()
    if not stripped or stripped.startswith('#'):
        return None
    return pattern.match(stripped)

def destination(src, extra):
    dest_match = re.search(r':([^;|]+)', extra)
    return dest_match.group(1) if dest_match else src

def is_file(src):
    return (dump_path / src).is_file()

# Logical mount points may be embedded in another partition on older layouts.
# Keep physical source paths separate from their logical install destinations.
embedded_roots = {
    'system_ext': ('system/system_ext', 'system/system/system_ext'),
    'product': ('system/product', 'system/system/product'),
    'odm': ('vendor/odm', 'vendor/vendor/odm'),
    'vendor_dlkm': ('vendor/vendor_dlkm',),
    'odm_dlkm': ('vendor/odm_dlkm', 'odm/odm_dlkm'),
    'system_dlkm': ('system/system_dlkm', 'system/system/system_dlkm'),
}

def physical_sources(logical):
    root, sep, suffix = logical.partition('/')
    if not sep:
        return []
    candidates = [logical, f'{root}/{logical}']
    candidates.extend(f'{parent}/{suffix}' for parent in embedded_roots.get(root, ()))
    sources = []
    for candidate in dict.fromkeys(candidates):
        if not is_file(candidate):
            continue
        # DumprX may expose the same file through directory symlinks. Two
        # spellings of one inode are not two possible firmware sources.
        if any((dump_path / candidate).samefile(dump_path / other) for other in sources):
            continue
        sources.append(candidate)
    return sources

original_canonical_destinations = set()
for raw in original.splitlines():
    match = parts(raw)
    if match:
        src = match.group(2)
        if is_file(src):
            original_canonical_destinations.add(destination(src, match.group(3)))

entries, new_lines = 0, []
repaired, missing, ambiguous, duplicates = [], [], [], []
claimed_destinations = set(original_canonical_destinations)
seen_direct_destinations = set()
for number, raw in enumerate(original.splitlines(keepends=True), 1):
    match = parts(raw)
    if not match:
        new_lines.append(raw)
        continue
    prefix, src, extra = match.groups()
    if src.startswith('/') or '\\' in src or '..' in Path(src).parts:
        raise SystemExit(f'::error::Suspicious proprietary source at line {number}: {src!r}')
    entries += 1
    if is_file(src):
        target = destination(src, extra)
        if target in seen_direct_destinations:
            duplicates.append({'line': number, 'source': src, 'candidate': src, 'destination': target})
            new_lines.append(f'# GENERATED_BLOB_DUPLICATE: {raw.strip()}\n' if policy == 'skip' else raw)
        else:
            seen_direct_destinations.add(target)
            new_lines.append(raw)
        continue

    root, sep, suffix = src.partition('/')
    options = []  # (physical_src, logical_dst)
    if root in system_subdirs:
        for part in partitions:
            logical = f'{part}/{src}'
            options.extend((candidate, logical) for candidate in physical_sources(logical))
    elif root in partitions and sep:
        options.extend((candidate, src) for candidate in physical_sources(src))
        # Catalogs may list both odm/... and vendor/odm/... for one file.
        # After normalization the embedded spelling belongs to the standalone
        # logical partition; do not create a second install rule in vendor.
        for logical_root, parents in embedded_roots.items():
            for parent in parents:
                if src.startswith(parent + '/'):
                    logical = logical_root + src[len(parent):]
                    options.extend((candidate, logical) for candidate in physical_sources(logical))
        options = list(dict.fromkeys(options))

    # The implicit location of unqualified etc/lib64/... paths is /system.
    # When multiple partitions contain same relative path, prefer /system.
    # Otherwise relocate only with exactly one resolved location.
    system_options = [option for option in options if option[1].startswith('system/')]
    if root in system_subdirs and system_options:
        best = system_options[0]
    elif len(options) == 1:
        best = options[0]
    else:
        best = None

    if best:
        physical, logical = best
        # Nested storage must not change the intended install partition.
        # Preserve explicit destinations and all extraction flags/hashes.
        if ':' in extra:
            new_extra = extra
        elif physical != logical:
            new_extra = ':' + logical + extra
        else:
            new_extra = extra
        target = destination(logical, new_extra)
        if target in claimed_destinations:
            duplicates.append({'line': number, 'source': src, 'candidate': physical, 'destination': target})
            if policy == 'skip':
                new_lines.append(f'# GENERATED_BLOB_DUPLICATE: {raw.strip()}\n')
            else:
                new_lines.append(raw)
            continue
        claimed_destinations.add(target)
        replacement = prefix + physical + new_extra
        new_lines.append(raw.replace(raw.strip(), replacement, 1))
        repaired.append({'line': number, 'from': src, 'to': physical, 'install_as': target})
        continue
    issue = {'line': number, 'source': src,
             'reason': 'ambiguous' if options else 'not_found',
             'candidates': [source for source, _ in options]}
    if options:
        ambiguous.append(issue)
    else:
        missing.append(issue)
    if policy == 'skip':
        new_lines.append(f'# GENERATED_BLOB_UNAVAILABLE: {raw.strip()}\n')
    else:
        new_lines.append(raw)

issues = missing + ambiguous
report = {
    'input': str(list_path), 'dump': str(dump_path), 'policy': policy,
    'entries': entries, 'repaired': repaired, 'missing': missing,
    'ambiguous': ambiguous, 'duplicate_entries': duplicates,
    'skipped_entries': len(issues) + len(duplicates) if policy == 'skip' else 0,
    'firmware_files_modified': False,
}
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
list_path.write_text(''.join(new_lines), encoding='utf-8')
print(f'Vendor preflight: {entries} entries; repaired paths {len(repaired)}; '
      f'unavailable {len(missing)}; ambiguous {len(ambiguous)}; '
      f'duplicate entries {len(duplicates)}; policy={policy}')
for item in repaired[:60]:
    print(f'REMAP line {item["line"]}: {item["from"]} => {item["to"]} '
          f'(install as {item["install_as"]})')
for issue in issues[:100]:
    print(f'UNAVAILABLE line {issue["line"]}: {issue["source"]} ({issue["reason"]}) '
          + ','.join(issue['candidates']))
for issue in duplicates[:30]:
    print(f'DUPLICATE line {issue["line"]}: {issue["source"]} => {issue["destination"]}')
if policy == 'strict' and (issues or duplicates):
    raise SystemExit(f'::error::{len(issues)} missing/ambiguous blobs, '
                     f'{len(duplicates)} duplicates; see vendor-preflight.json')
# Large mismatch likely means the dump layout or generator is broken.
if policy == 'skip' and entries and len(issues) > max(20, int(entries * 0.02)):
    raise SystemExit(f'::error::{len(issues)} of {entries} proprietary entries are missing/ambiguous '
                     '(>2% or >20 files). The dump or generator needs repair.')
