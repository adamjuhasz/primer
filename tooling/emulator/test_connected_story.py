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

        opening = archive(0, 1, 9, 80041)
        second = archive(0, 2, 8, 80041)
        branch = archive(0, 7, 9, 200123, 16)
        reset = archive(1, 1, 9, 80041)
        states = [dict(story='0', pages='0', pending='false', spendMicros='0', keyStored='false'),
                  opening, opening, opening, second, second, second, archive(0, 3, 7, 80041),
                  archive(0, 4, 6, 80041), archive(0, 5, 10, 120082), archive(0, 6, 9, 120082),
                  branch, branch, archive(0, 8, 8, 200123, 17), reset, reset, archive(1, 2, 8, 80041)]
        d = MagicMock(serial='emulator-5620')
        d.run.side_effect = [None, 1, 1, 1, "slider", "slider", 1,
                             2, 2, 1, 2, 3, 5, 6, 6, 7, 6, 5, 8, 8, 9]
        d.shell.return_value = 'page=1 unit=us writing-ten-pages=10'
        apk = MagicMock()
        apk.return_value.__enter__.return_value.read.return_value = b'offline fixture received'
        state = MagicMock(side_effect=states)
        with patch.multiple(reader, lab_owner=lambda _: True, ZipFile=apk, state=state, lab_apk=MagicMock(),
                            check_apk=MagicMock(), awake=MagicMock(), verify=MagicMock(), press=MagicMock()), \
                patch.object(reader.time, 'sleep'), patch('builtins.print'):
            reader.test(d)
        self.assertEqual(state.call_count, len(states))
        self.assertEqual(d.boot.call_count, 2)

    def test_old_per_page_receipts_fail_the_new_opening(self):
        state = dict(story='0', pages='1', buffered='9', pending='false', spendMicros='80410',
                     unknownPrices='0', readyFrom='1', speechUnresolved='0', speechSkipped='0',
                     speechEstimateMicros='800', keyStored='true', narrator='sarah')
        with patch.object(reader, 'state', return_value=state), patch.object(reader.time, 'sleep'), \
                patch.object(reader.time, 'monotonic', side_effect=[0, 1, 20]):
            with self.assertRaisesRegex(RuntimeError, '80041'):
                reader.expect(None, 0, 1, 9, 10, 1)
