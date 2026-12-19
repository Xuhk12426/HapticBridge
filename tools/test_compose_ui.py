"""Exercise the installed integrated companion on a disposable portrait emulator without USB."""
import argparse
import re
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE = 'dev.hapticbridge.artemislab.noirdebug'


def run(adb, serial):
    if not re.fullmatch(r'emulator-[0-9]+', serial):
        raise ValueError('Select a disposable Android emulator')

    def shell(*args):
        return subprocess.check_output([adb, '-s', serial, 'shell', *map(str, args)], text=True)

    def find(label):
        for _ in range(3):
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
        raise AssertionError('Missing control or state: ' + label)

    def tap(label):
        node = find(label)
        x1, y1, x2, y2 = map(int, re.findall(r'\d+', node.get('bounds')))
        shell('input', 'tap', (x1+x2)//2, (y1+y2)//2)
        print('Tapped', label, flush=True)
        time.sleep(0.45)

    shell('am', 'start', '-S', '-W', '-n', PACKAGE + '/dev.hapticbridge.mobile.MainActivity')
    # Check both gesture navigation and tab taps at the device's own resolution.
    width, height = map(int, re.findall(r'(\d+)x(\d+)', shell('wm', 'size'))[-1])
    find('Stream to phone')
    shell('input', 'swipe', width*9//10, height//2, width//10, height//2, 275)
    find('Haptic mixer')
    tap('Play')
    find('Stream to phone')
    tap('Studio')
    tap('Input monitor')
    find('Waiting for Kishi input')
    tap('Cues')
    tap('Left grip')
    find('Selected: Left grip')
    # Compose uses checked for selected non-tab controls in the API 29 accessibility tree.
    cue = find('Left grip')
    assert 'true' in (cue.get('checked'), cue.get('selected')), 'Missing selected cue state'
    tap('Right grip')
    find('Selected: Right grip')
    assert find('Left grip').get('checked') == 'false', 'Previous cue still selected'
    assert find('Play selected').get('enabled') == 'false', 'USB playback must be gated'
    tap('Motion')
    find('Motion sensors')
    tap('Latency')
    find('Wireless latency')
    tap('Tools')
    find('Wireless haptics and input')
    tap('Back')
    tap('Devices')
    find('Paired PCs')
    tap('Settings')
    tap('Done')
    tap('Play')
    find('Stream to phone')
    print('Compose interaction smoke passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adb', default='adb')
    parser.add_argument('--serial', required=True)
    args = parser.parse_args()
    run(args.adb, args.serial)
