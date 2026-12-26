"""Independent navigation stress. Does not supersede the full kiosk matrix."""
import os
import random
from exercise import Device, verify_kiosk, shot, require

def stress(d):
    require(d.api==34,'Require API 34 kiosk')
    verify_kiosk(d)
    rng=random.Random(481)
    # Each guarded batch contains only fixed Android shell verbs and generated integers.
    # Stop immediately at focus loss, before the next action.
    for batch in range(40):
        actions=[]
        for n in range(25):
            key=rng.choice(['KEYCODE_BACK','KEYCODE_HOME','KEYCODE_DPAD_LEFT','KEYCODE_DPAD_RIGHT'])
            x,y=rng.randrange(480),rng.randrange(640)
            action=rng.choice(['keyevent '+key,f'tap {x} {y}',f'swipe {x} {y} 240 320 60'])
            actions.append(f'input {action} || exit 2; sleep 0.04; '
                           f'dumpsys window displays | grep -F mCurrentFocus | grep -qF org.primer.book/ || exit 3;')
        try:
            d.shell(' '.join(actions),timeout=30)
            verify_kiosk(d)
        except Exception:
            shot(d,'stress-failure')
            raise
        print('seed 481 navigation events with per-event window checks:',(batch+1)*25,flush=True)

if __name__=='__main__':
    stress(Device(os.getenv('SERIAL')))
