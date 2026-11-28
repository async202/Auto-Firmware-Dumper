"""Run with a patched decompiler on PYTHONPATH and its ply dependency installed."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from sepolicy.cil_policy import (
    get_needed_build_flags, parse_dump_policy_contexts, parse_dump_policy_rules,
)
from sepolicy.policy import product, system_ext, vendor
from sepolicy.rule import Rule
from sepolicy.rule_container import RuleContainer
from sepolicy.source_text import SourceText, PolicyFileType
from utils.frozendict import FrozenDict


class LegacyCompatibility(unittest.TestCase):
    def test_old_branch_has_no_flags(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(get_needed_build_flags(Path(d)/'Android.bp'), frozenset())

    def test_modern_flags_still_parsed(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'Android.bp'
            p.write_text('se_flags { name: "test", flags: ["FLAG_A", "FLAG_B"], }')
            self.assertEqual(get_needed_build_flags(p), frozenset({'FLAG_A','FLAG_B'}))

    def test_missing_flag_macros_only(self):
        text = SourceText()
        self.assertIsNone(text.get_path(PolicyFileType.FLAGGING_MACROS))
        self.assertEqual(text.get_text(PolicyFileType.FLAGGING_MACROS), '')
        with self.assertRaises(AssertionError):
            text.get_path(PolicyFileType.ACCESS_VECTORS)

    def test_optional_partition_retains_environment(self):
        inherited = RuleContainer()
        inherited.add(Rule('attribute', ('test_inherited',)))
        environment = SimpleNamespace(rules=inherited, conditional_types_map={}, classmap=object())
        index = Mock()
        index.get.return_value = environment
        index.find.return_value = environment
        with tempfile.TemporaryDirectory() as d:
            for policy in (product, system_ext):
                result = parse_dump_policy_rules(index, Path(d), policy,
                                                 SimpleNamespace(version='31.0'), False)
                self.assertEqual(set(result[0]), set(inherited))
                self.assertIs(result[1], environment.classmap)
            self.assertIsNone(parse_dump_policy_rules(index, Path(d), vendor,
                                                      SimpleNamespace(version='31.0'), False))

    def test_optional_context_directory(self):
        with tempfile.TemporaryDirectory() as d:
            for partition in ('product', 'system_ext'):
                self.assertEqual(parse_dump_policy_contexts(Path(d), partition,
                                  FrozenDict({}), partition, False), {})
            with self.assertRaises(AssertionError):
                parse_dump_policy_contexts(Path(d), 'vendor',
                                           FrozenDict({'file_contexts':'file_contexts'}), 'vendor', False)


if __name__ == '__main__':
    unittest.main()
