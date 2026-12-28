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

    def find(label, attempts=12):
        for _ in range(attempts):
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
                    if label in ("Left grip", "Right grip") and node.get("clickable") != "true":
                        continue  # Passive PCM meter label, not a cue selector.
                    return node
            time.sleep(.3)
        raise AssertionError('Missing control or state: ' + label)

    def tap(label):
        node = find(label)
        x1, y1, x2, y2 = map(int, re.findall(r'\d+', node.get('bounds')))
        shell('input', 'tap', (x1+x2)//2, (y1+y2)//2)
        print('Tapped', ascii(label), flush=True)
        time.sleep(0.45)

    def screenshot(name):
        if screens:
            screens.mkdir(parents=True, exist_ok=True)
            image = subprocess.check_output([adb, '-s', serial, 'exec-out', 'screencap', '-p'])
            (screens / (name + '.png')).write_bytes(image)

    def exists(label):
        try:
            find(label, 2)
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
    find('Connect')
    assert not exists('Search PC games'), 'PC search must be locked before authentication'
    assert not exists('Play on PC'), 'No remote launch before authentication'
    assert not exists('DualSense controller input diagram and local touchpad')
    screenshot('Android-Play')
    tap('Connect')
    find('Manage')
    screenshot('Android-PC')
    tap('Manage')
    find('Automatic reconnect')
    tap('Automatic reconnect')
    tap('Automatic reconnect')
    tap('Connect to last PC on launch')
    tap('Connect to last PC on launch')
    screenshot('Android-Paired-PCs')
    tap('Enter pairing code')
    find('Import file')
    screenshot('Android-Pairing-code')
    tap('Back')
    tap('Done')
    tap('Haptics')
    find('Controller renderer')
    assert not exists('Initialize USB'), 'USB initialization requires a detected, authorized controller'
    assert not exists('Disconnect USB'), 'USB disconnect requires a local session'
    find('DualSense controller input diagram and local touchpad')
    screenshot('Android-Haptics')
    tap('Controller renderer')
    tap('Profile F · Sensa HD Direct (experimental)')
    find('Profile F · Sensa HD Direct (experimental)  ▾')
    tap('Controller renderer')
    tap('Profile E · HyperSense Native (V2 Pro)')
    seek('Advanced customization  ⌄')
    tap('Advanced customization  ⌄')
    seek('Grip balance')
    screenshot('Android-Advanced')
    shell('input','swipe',width//2,height//4,width//2,height*3//4,350)
    tap('Advanced customization  ⌃')
    seek('Local diagnostics  ⌄')
    tap('Local diagnostics  ⌄')
    seek('Left grip')
    tap('Left grip')
    find('Selected: Left grip')
    tap('Right grip')
    find('Selected: Right grip')
    seek('Play selected')
    assert find('Play selected').get('enabled') == 'false', 'USB playback must be gated'
    assert not exists('Diagnostics'), 'Diagnostics must remain in Windows'
    tap('Play')
    seek('Streaming library')
    tap('Settings')
    find('Export diagnostic report')
    seek('Font')
    tap('Font')
    find('Search fonts')
    tap('Search fonts')
    shell('input','text','Serif')
    find('Serif')
    assert not exists('Monospace'), 'Font search must actually filter'
    tap('Serif')
    screenshot('Android-Serif')
    tap('Font')
    tap('System default')
    seek('Language')
    tap('Language')
    tap('Search languages')
    shell('input','text','Chinese')
    find('简体中文（预览）')
    assert not exists('English'), 'Language search must filter by English alias'
    tap('简体中文（预览）')
    seek('语言')
    screenshot('Android-ChineseSettings')
    tap('语言')
    tap('English')
    seek('PlayStation specific buttons')
    tap('PlayStation specific buttons')
    tap('PlayStation specific buttons')
    tap('Done')
    seek('Streaming library')
    tap('Streaming library')
    seek('Hosts')
    screenshot('Android-Artemis')
    tap('Play PC audio')
    tap('Play PC audio')
    shell('input', 'keyevent', 'KEYCODE_BACK')
    print('Compose interaction smoke passed')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adb', default='adb')
    parser.add_argument('--serial', required=True)
    parser.add_argument('--screenshots')
    args = parser.parse_args()
    run(args.adb, args.serial, args.screenshots)
