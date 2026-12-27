package org.primer.test;

import android.graphics.Point;
import com.android.uiautomator.core.UiDevice;
import com.android.uiautomator.core.UiObject;
import com.android.uiautomator.core.UiSelector;
import com.android.uiautomator.testrunner.UiAutomatorTestCase;

/** Temporary shell UIAutomator test. Never packaged inside Primer. */
@SuppressWarnings("deprecation")
public final class HandheldTouch extends UiAutomatorTestCase {
    private static final String BOOK = "org.primer.book";

    public void testTwoFingers() {
        UiDevice device = getUiDevice();
        assertEquals(480, device.getDisplayWidth());
        assertEquals(640, device.getDisplayHeight());
        UiObject page = new UiObject(new UiSelector().packageName(BOOK));
        int[][] paths = {
            {100, 290, 380, 290, 105, 294, 375, 292}, // two-finger tap
            {185, 300, 295, 300, 35, 100, 445, 500},  // spread
            {30, 90, 450, 525, 200, 300, 280, 320},   // pinch
            {125, 635, 355, 635, 140, 180, 340, 180},
            {3, 250, 475, 270, 205, 240, 275, 260},
            {130, 2, 350, 2, 130, 530, 350, 530},     // two-finger shade
            {100, 5, 380, 5, 100, 555, 380, 555}
        };
        for (int i = 0; i < paths.length; i++) {
            int[] p = paths[i];
            assertTrue("Reader unavailable before " + i, page.exists());
            assertTrue("Rejected gesture " + i, page.performTwoPointerGesture(
                    new Point(p[0], p[1]), new Point(p[2], p[3]),
                    new Point(p[4], p[5]), new Point(p[6], p[7]), i == 0 ? 10 : 45));
            sleep(350);
            assertTrue("Reader unavailable after " + i, page.exists());
            System.out.println("Primer checked gesture " + i);
        }
    }
}
