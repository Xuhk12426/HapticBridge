"""Exercise the installed integrated companion on a disposable portrait emulator without USB."""
import argparse
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE = 'dev.hapticbridge.artemislab.noirdebug'


def run(adb, serial, screenshot_dir=None):
    if not re.fullmatch(r'emulator-[0-9]+', serial):
        raise ValueError('Select a disposable Android emulator')

    def shell(*args):
        return subprocess.check_output([adb, '-s', serial, 'shell', *map(str, args)], text=True, encoding='utf-8')

    def find(label):
        for _ in range(12):
            shell('uiautomator', 'dump', '/sdcard/hb-ui.xml')
            xml = shell('cat', '/sdcard/hb-ui.xml')
            if '<hierarchy' not in xml:
                continue
            tree = ET.fromstring(xml[xml.index('<hierarchy'):xml.index('</hierarchy>') + len('</hierarchy>')])
            for node in tree.iter('node'):
                if node.get('package') == PACKAGE and label in (node.get('text'), node.get('content-desc')):
                    # Compose exposes text as a child of a disabled button.
                    parents = {child: parent for parent in tree.iter() for child in parent}
                    while node in parents and node.get("clickable") != "true" and node.get("enabled") != "false":
                        node = parents[node]
                    return node
            time.sleep(.3)
        raise AssertionError('Missing control or state: ' + label)

    def tap(label):
        node = find(label)
        x1, y1, x2, y2 = map(int, re.findall(r'\d+', node.get('bounds')))
        shell('input', 'tap', (x1+x2)//2, (y1+y2)//2)
        print('Tapped', label, flush=True)
        time.sleep(0.45)

    def screenshot(name):
        if screens:
            screens.mkdir(parents=True, exist_ok=True)
            image = subprocess.check_output([adb, '-s', serial, 'exec-out', 'screencap', '-p'])
            (screens / (name + '.png')).write_bytes(image)

    def exists(label):
        try:
            find(label)
            return True
        except AssertionError:
            return False

    def seek(label):
        for _ in range(5):
            if exists(label):
                return
            shell('input', 'swipe', width//2, height*4//5, width//2, height//4, 350)
            time.sleep(.3)
        raise AssertionError('Could not scroll to ' + label)

    from pathlib import Path
    screens = Path(screenshot_dir) if screenshot_dir else None
    shell('am', 'start', '-S', '-W', '-n', PACKAGE + '/dev.hapticbridge.mobile.MainActivity')
    width, height = map(int, re.findall(r'(\d+)x(\d+)', shell('wm', 'size'))[-1])
    find('Stream to phone')
    screenshot('Android-Play')
    tap('Haptics')
    find('Rendering mode')
    assert not exists('Initialize USB'), 'USB initialization requires a detected, authorized controller'
    assert not exists('Disconnect USB'), 'USB disconnect requires a local session'
    screenshot('Android-Haptics')
    tap('Rendering mode')
    tap('Sensa HD Hardware-Specific - Profile F')
    find('Sensa HD Hardware-Specific - Profile F  ▾')
    tap('Rendering mode')
    tap('V2 Pro Specific - Profile E')
    seek('Advanced customization')
    tap('Advanced customization')
    seek('Grip balance')
    screenshot('Android-Advanced')
    tap('Advanced customization')
    seek('Left grip')
    tap('Left grip')
    find('Selected: Left grip')
    tap('Right grip')
    find('Selected: Right grip')
    assert find('Play selected').get('enabled') == 'false', 'USB playback must be gated'
    tap('Diagnostics')
    find('Diagnostics')
    find('Waiting for Kishi input')
    assert not exists('Stop playback'), 'Stop must be contextual'
    screenshot('Android-Diagnostics')
    tap('Motion')
    find('Motion sensors')
    tap('Latency')
    find('Wireless latency')
    tap('Tools')
    find('Wireless haptics and input')
    tap('Back')
    tap('Play')
    find('Stream to phone')
    tap('Settings')
    seek('Tap touchpad to click')
    tap('Tap touchpad to click')
    tap('Tap touchpad to click')
    tap('Done')
    tap('Stream to phone')
    find('Hosts')
    screenshot('Android-Artemis')
    tap('Artemis audio')
    tap('Artemis audio')
    shell('input', 'keyevent', 'KEYCODE_BACK')
    print('Compose interaction smoke passed')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adb', default='adb')
    parser.add_argument('--serial', required=True)
    parser.add_argument('--screenshots')
    args = parser.parse_args()
    run(args.adb, args.serial, args.screenshots)
