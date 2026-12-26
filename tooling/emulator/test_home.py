import unittest
from exercise import home_task


class HomeTests(unittest.TestCase):
    def test_provisioning_requires_live_primer_home(self):
        line = '* Task{3702ce3 #24 type=home A=10141:org.primer.book U=0 visible=true sz=1}'
        self.assertTrue(home_task(line))
        self.assertTrue(home_task(line.replace('A=10141:org.primer.book','I=org.primer.book/.BookActivity')))
        for wrong in ('', line.replace('home','standard'), line.replace('true','false'),
                      line.replace('book', 'book.other'), line.replace('book', 'book2'),
                      line.replace('A=10141:org.primer.book','I=com.android.launcher3/.QuickstepLauncher')
                      + '\nResumedActivity: org.primer.book/.BookActivity'):
            self.assertFalse(home_task(wrong))
