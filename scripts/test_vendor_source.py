#!/usr/bin/env python3
"""Integration regression: preflight paths must survive extract-utils setup.

Requires PYTHONPATH pointing at LineageOS extract-utils 22.1.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from extract_utils.extract import ExtractCtx
from extract_utils.file import FileList
from extract_utils.source import create_disk_source
from prepare_vendor_source import prepare

SCRIPTS = Path(__file__).parent


def snapshot(root):
    return {str(p.relative_to(root)): (p.readlink().as_posix() if p.is_symlink()
            else hashlib.sha256(p.read_bytes()).hexdigest())
            for p in root.rglob('*') if p.is_symlink() or p.is_file()}


class VendorSourceTest(unittest.TestCase):
    def test_preflight_then_actual_copy_after_upstream_normalization(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            original = base / 'dump'
            sources = {
                'system/system/lib/libsample.so': b'system blob',
                'system/system/system_ext/etc/audio.xml': b'audio policy',
                'vendor/odm/etc/manifest.xml': b'odm manifest',
                'vendor/lib/libsample.so': b'vendor blob',
            }
            for name, data in sources.items():
                p = original / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
            # Match DumprX's additional alias for the embedded directory.
            (original / 'system/system_ext').symlink_to('system/system_ext', target_is_directory=True)
            before = snapshot(original)
            alias_list = base / 'alias-list.txt'
            alias_list.write_text('system_ext/etc/audio.xml\n')
            alias_report = base / 'alias-report.json'
            subprocess.run([sys.executable, str(SCRIPTS / 'vendor_preflight.py'),
                            str(alias_list), str(original), str(alias_report), 'strict'], check=True)
            self.assertFalse(json.loads(alias_report.read_text())['ambiguous'])
            staging = base / 'vendor-source'
            prepare(original, staging)
            listing = base / 'proprietary-files.txt'
            listing.write_text('system/lib/libsample.so\nsystem_ext/etc/audio.xml\n'
                               'odm/etc/manifest.xml\nvendor/odm/etc/manifest.xml\nvendor/lib/libsample.so\n')
            report_path = base / 'preflight.json'
            subprocess.run([sys.executable, str(SCRIPTS / 'vendor_preflight.py'),
                            str(listing), str(staging), str(report_path), 'skip'], check=True)
            report = json.loads(report_path.read_text())
            self.assertFalse(report['missing'])
            self.assertFalse(report['ambiguous'])
            self.assertEqual(len(report['duplicate_entries']), 1)
            files = FileList()
            files.add_from_lines(listing.read_text().splitlines())
            stage_before = snapshot(staging)
            # This is the upstream call that used to invalidate physical paths.
            source = create_disk_source(str(staging), ExtractCtx(extract_partitions=list(files.partitions)))
            output = base / 'proprietary'
            for file in files.all_files:
                self.assertTrue(source.copy_file_to_dir(file, str(output)), file.src)
                self.assertEqual((output / file.dst).read_bytes(), (staging / file.src).read_bytes())
            self.assertEqual(stage_before, snapshot(staging))
            self.assertEqual(before, snapshot(original))
            # Editing the staged input cannot affect the firmware dump.
            (staging / 'odm/etc/manifest.xml').write_bytes(b'staged edit')
            self.assertEqual(before, snapshot(original))

    def test_rejects_existing_or_nested_destinations(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = root / 'dump'
            original.mkdir()
            for target in (root, original, original / 'copy'):
                with self.assertRaises(ValueError):
                    prepare(original, target)


if __name__ == '__main__':
    unittest.main()
