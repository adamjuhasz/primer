import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image
import home_escape


class EscapeTests(unittest.TestCase):
    def setUp(self):
        reference = Path(__file__).resolve().parents[2] / 'docs/evidence/primer-r1-api37-shade.png'
        with Image.open(reference) as image:
            self.strip = image.convert('RGB')
        self.page = self.strip.copy()
        self.page.paste('white', (0, 0, 480, 28))

    def test_only_reviewed_strip_on_top_gestures(self):
        for name in home_escape.PROBES:
            if name in ('shade', 'shade-twice', 'shade-tap', 'top-left', 'top-right'):
                self.assertTrue(home_escape.transient_strip(self.page, self.strip, name, 37))
            else:
                with self.assertRaises(RuntimeError):
                    home_escape.transient_strip(self.page, self.strip, name, 37)
        with self.assertRaises(RuntimeError):
            home_escape.transient_strip(self.page, self.strip, 'shade', 36)

    def test_unknown_pixels_rejected(self):
        for point in [(1, 1), (1, 28), (1, 639), (200, 250)]:
            frame = self.strip.copy()
            frame.putpixel(point, (255, 0, 255))
            with self.assertRaises(RuntimeError):
                home_escape.transient_strip(self.page, frame, 'shade', 37)

    @patch('home_escape.time.sleep')
    @patch('home_escape.locked_home')
    @patch('home_escape.check_apk')
    @patch('home_escape.lab_owner', return_value=True)
    def test_double_swipe(self, owner, apk, locked, sleep):
        device = Mock(serial=next(iter(home_escape.HARETIC_LABS)), api=37)
        device.shell.side_effect = ['Physical size: 480x640', 'Physical density: 186',
                                    'package:' + home_escape.PKG, '', '']
        with patch('home_escape.observe', side_effect=[self.page, self.strip, self.strip, self.page]):
            home_escape.probe(device, ['shade-twice'])
        self.assertEqual(locked.call_count, 5)
        for frames in ([self.page, self.strip, self.strip, self.strip],
                       [self.page, Image.new('RGB', self.page.size)],
                       [self.page, self.strip, Image.new('RGB', self.page.size)]):
            device.shell.side_effect = ['Physical size: 480x640', 'Physical density: 186',
                                        'package:' + home_escape.PKG, '', '']
            with patch('home_escape.observe', side_effect=frames), self.assertRaises(RuntimeError):
                home_escape.probe(device, ['shade-twice'])
