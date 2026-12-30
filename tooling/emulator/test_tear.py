"""Test the benchmark dispatcher without opening an ADB connection."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import exercise


class TearTests(unittest.TestCase):
    def test_reject_other_targets_before_install(self):
        with patch.object(exercise, 'install') as install:
            for serial in ['emulator-5578', 'usb', None]:
                with self.assertRaisesRegex(RuntimeError, 'non-kiosk'):
                    exercise.bench_tear(Mock(serial=serial))
            install.assert_not_called()

    @patch.object(exercise, 'install')
    def test_both_routes_must_report_both_passes(self, install):
        def report(route, passes=(1, 2)):
            return ''.join(f'NotePageBenchmark {route} pass={n} frames=60 processCpuMs=200\n'
                           for n in passes) + 'OK (1 test)\n'
        d = Mock(serial='emulator-5570')
        d.name = 'reader'
        with tempfile.TemporaryDirectory() as tmp, patch.object(exercise, 'OUT', Path(tmp)):
            for bad in [report('mesh'), report('shader', (1,)), report('shader', (1, 1))]:
                d.shell.side_effect = [report('mesh'), bad]
                with self.assertRaisesRegex(RuntimeError, 'Incomplete shader'):
                    exercise.bench_tear(d)
                self.assertFalse((Path(tmp) / 'reader-tear-shader.txt').exists())
            d.shell.side_effect = [report('mesh'), report('shader')]
            exercise.bench_tear(d)
            install.assert_called_with(d, True)
            for route in ['mesh', 'shader']:
                self.assertEqual((Path(tmp) / f'reader-tear-{route}.txt').read_text(), report(route))
