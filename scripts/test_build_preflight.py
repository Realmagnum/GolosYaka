#!/usr/bin/env python3
"""Regression tests: invalid resources must not destroy an existing bundle."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BundlePreflightTests(unittest.TestCase):
    def stage(self, source, target):
        env = dict(os.environ, GOLOSYAKA_RESOURCES_DIR=str(source))
        return subprocess.run(
            ['bash', '-c', 'source "$1/scripts/build_common.sh"; stage_bundle "$2" /missing/binary 1.22.0 1',
             'test', str(ROOT), str(target)], env=env, capture_output=True, text=True)

    def test_invalid_sources_preserve_previous_bundle(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            target = root / 'Previous.app'
            resources = target / 'Contents' / 'Resources'
            resources.mkdir(parents=True)
            sentinel = target / 'keep.txt'
            sentinel.write_text('previous working build')
            incomplete = root / 'incomplete'
            incomplete.mkdir()
            for source in [root / 'missing', resources, incomplete]:
                with self.subTest(source=source):
                    result = self.stage(source, target)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(sentinel.read_text(), 'previous working build')
                    self.assertNotIn('cp:', result.stderr)


if __name__ == '__main__':
    unittest.main()
