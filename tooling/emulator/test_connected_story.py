"""Exercise the connected reader harness with synthetic status and frames, without ADB."""
import unittest
from unittest.mock import MagicMock, patch

import connected_story as reader


class BatchHarnessTests(unittest.TestCase):
    def test_opening_refill_branch_and_cold_restore(self):
        def archive(story, visible, buffered, micros, ready=None):
            return dict(story=str(story), pages=str(visible), buffered=str(buffered), pending='false',
                        spendMicros=str(micros), unknownPrices='0', readyFrom=str(ready or visible),
                        speechUnresolved='0', speechSkipped='0', speechEstimateMicros='800',
                        keyStored='true', narrator=('sarah', 'george')[story])

        opening = archive(0, 1, 15, 32082)
        second = archive(0, 2, 14, 32082)
        eighth = archive(0, 8, 8, 32082)
        tenth = archive(0, 10, 14, 48123)
        branch = archive(0, 11, 15, 80205, 25)
        reset = archive(1, 1, 15, 32082)
        states = [dict(story='0', pages='0', pending='false', spendMicros='0', keyStored='false'),
                  opening, opening, opening, opening, second, second, second,
                  *[archive(0, n, 16 - n, 32082) for n in range(3, 8)],
                  eighth, eighth, eighth, eighth,
                  archive(0, 9, 15, 48123), tenth, tenth, branch, branch, branch,
                  archive(0, 12, 14, 80205, 26), reset, reset, archive(1, 2, 14, 32082)]
        d = MagicMock(serial='emulator-5620')
        d.run.side_effect = [None, 1, 1, 1, "slider", "slider", 1,
                             2, 2, 1, 2, 8, 8, "prompt", "prompt",
                             10, 8, 25, 25, 26, 25, 8, 30, 30, 31]
        d.shell.return_value = 'page=1 unit=us writing-eight-pages=10 cached=200 decode=35000 present=1020000'
        apk = MagicMock()
        apk.return_value.__enter__.return_value.read.return_value = b'offline fixture received'
        state = MagicMock(side_effect=states)
        with patch.multiple(reader, lab_owner=lambda _: True, ZipFile=apk, state=state, lab_apk=MagicMock(),
                            check_apk=MagicMock(), awake=MagicMock(), verify=MagicMock(), press=MagicMock()), \
                patch.object(reader.time, 'sleep'), patch('builtins.print'):
            reader.test(d)
        self.assertEqual(state.call_count, len(states))
        self.assertEqual(d.boot.call_count, 2)

    def test_automatic_advance_before_keep_going_tap_fails(self):
        eighth = dict(story='0', pages='8', readyFrom='8', buffered='8', pending='false',
                      spendMicros='32082', unknownPrices='0', speechEstimateMicros='800',
                      speechUnresolved='0', speechSkipped='0')
        for changed in (dict(eighth, pages='9', readyFrom='9', buffered='15'),
                        dict(eighth, spendMicros='48123')):
            with self.subTest(changed=changed):
                d = MagicMock()
                d.run.side_effect = ['picture', 'prompt']
                with patch.object(reader, 'state', side_effect=[eighth, changed]), patch.object(reader.time, 'sleep'):
                    with self.assertRaisesRegex(RuntimeError, 'Page 8 changed before Keep going'):
                        reader.wait_for_keep_going(d, eighth)
                d.shell.assert_not_called()

    def test_old_per_page_receipts_fail_the_new_opening(self):
        state = dict(story='0', pages='1', buffered='15', pending='false', spendMicros='80410',
                     unknownPrices='0', readyFrom='1', speechUnresolved='0', speechSkipped='0',
                     speechEstimateMicros='800', keyStored='true', narrator='sarah')
        with patch.object(reader, 'state', return_value=state), patch.object(reader.time, 'sleep'), \
                patch.object(reader.time, 'monotonic', side_effect=[0, 1, 26]):
            with self.assertRaisesRegex(RuntimeError, '32082'):
                reader.expect(None, 0, 1, 15, 4, 2)
