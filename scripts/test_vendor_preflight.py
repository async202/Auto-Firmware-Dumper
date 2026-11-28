#!/usr/bin/env python3
"""Exercise partition resolution without firmware downloads or extract-utils."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('vendor_preflight.py')


class VendorPreflightTest(unittest.TestCase):
    def check_list(self, entries, files, policy='skip'):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            dump = root / 'dump'
            dump.mkdir()
            for name in files:
                path = dump / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name)
            listing = root / 'proprietary-files.txt'
            listing.write_text(entries)
            report = root / 'report.json'
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(listing), str(dump), str(report), policy],
                capture_output=True, text=True)
            metadata = json.loads(report.read_text()) if report.exists() else None
            # Preflight must never edit or remove the firmware input.
            self.assertEqual({str(p.relative_to(dump)): p.read_text()
                              for p in dump.rglob('*') if p.is_file()},
                             {name: name for name in files})
            self.assertEqual((root / 'proprietary-files.generated-original.txt').read_text(), entries)
            return result, listing.read_text(), metadata

    def test_nested_partitions_preserve_destinations_and_flags(self):
        result, output, report = self.check_list(
            '-system_ext/lib/a.so;MODULE=a|123\nodm/etc/a.xml:odm/etc/custom.xml;COPY_ONLY\n',
            ['system/system/system_ext/lib/a.so', 'vendor/odm/etc/a.xml'])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(output, '-system/system/system_ext/lib/a.so:system_ext/lib/a.so;MODULE=a|123\n'
                                 'vendor/odm/etc/a.xml:odm/etc/custom.xml;COPY_ONLY\n')
        self.assertEqual(len(report['repaired']), 2)
        self.assertFalse(report['missing'])

    def test_standalone_partition_has_priority(self):
        entry = 'system_ext/lib/a.so\n'
        result, output, report = self.check_list(entry,
            ['system_ext/lib/a.so', 'system/system_ext/lib/a.so'], 'strict')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(output, entry)
        self.assertFalse(report['repaired'])

    def test_nested_sources_are_not_confused_with_other_partitions(self):
        result, output, report = self.check_list('system_ext/lib/a.so\n', ['vendor/lib/a.so'])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(report['missing']), 1)
        self.assertIn('GENERATED_BLOB_UNAVAILABLE', output)

    def test_ambiguous_layout_is_not_guessed(self):
        result, output, report = self.check_list('odm/etc/a.xml\n',
            ['vendor/odm/etc/a.xml', 'odm/odm/etc/a.xml'], 'strict')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(report['ambiguous']), 1)
        self.assertEqual(output, 'odm/etc/a.xml\n')

    def test_duplicate_logical_destination_is_skipped(self):
        result, output, report = self.check_list('odm/etc/a.xml\nodm/etc/a.xml\n',
            ['vendor/odm/etc/a.xml'])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(report['repaired']), 1)
        self.assertEqual(len(report['duplicate_entries']), 1)
        self.assertIn('GENERATED_BLOB_DUPLICATE', output)

    def test_normalized_catalog_alias_is_a_duplicate(self):
        result, output, report = self.check_list('odm/etc/a.xml\nvendor/odm/etc/a.xml\n',
            ['odm/etc/a.xml'])
        self.assertEqual(result.returncode, 0)
        self.assertFalse(report['missing'])
        self.assertEqual(len(report['duplicate_entries']), 1)
        self.assertIn('GENERATED_BLOB_DUPLICATE: vendor/odm/etc/a.xml', output)

    def test_direct_duplicate_is_reported(self):
        result, _, report = self.check_list('system_ext/etc/a.xml\nsystem_ext/etc/a.xml\n',
            ['system_ext/etc/a.xml'])
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(report['duplicate_entries']), 1)

    def test_large_missing_list_still_fails_in_skip_mode(self):
        result, _, report = self.check_list(''.join(f'vendor/lib/missing{i}.so\n' for i in range(21)), [])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(report['missing']), 21)
        self.assertIn('needs repair', result.stderr)

    def test_unqualified_paths_prefer_system_and_retain_install_location(self):
        result, output, _ = self.check_list('lib/a.so\n',
            ['system/system/lib/a.so', 'vendor/lib/a.so'], 'strict')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(output, 'system/system/lib/a.so:system/lib/a.so\n')


if __name__ == '__main__':
    unittest.main()
