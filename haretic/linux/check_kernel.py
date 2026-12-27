"""Offline structural checks for the R1 kernel outputs, not provenance or runtime tests."""
import argparse
import struct
import zlib
from pathlib import Path

LIMIT = 128 << 20
VERSION = '7.3.10-android17-0-r1-itskenny0'
FEATURES = """
ARM64 IKCONFIG ARCH_MEDIATEK PM SUSPEND MTK_MT6765_SPM_SLEEP MTK_MT6765_MCDI
POWER_SUPPLY BATTERY_MT6357 BATTERY_MT6357_R1_SOC CHARGER_RABBIT_R1
CHARGER_MT6370 THERMAL THERMAL_OF MTK_THERMAL MTK_SOC_THERMAL
WATCHDOG WATCHDOG_CORE WATCHDOG_HANDLE_BOOT_ENABLED MEDIATEK_WATCHDOG
INPUT_OCH1970 SECURITY_SELINUX ANDROID_BINDER_IPC MODULES
NET WIRELESS CFG80211 RFKILL BT BT_BREDR MTK_CONNECTIVITY MTK_CONN_WMT_AUTOLAUNCH
SOUND SND SND_PCM SND_SOC SND_SOC_MEDIATEK SND_SOC_MT6765 SND_SOC_MT6765_MT6357 SND_SOC_MT6357
I2C_MT65XX MEDIA_SUPPORT MEDIA_CAMERA_SUPPORT MEDIA_CONTROLLER VIDEO_DEV VIDEO_V4L2_SUBDEV_API
VIDEO_HI846 MTK_SENINF30 MTK_CAMSV VIDEOBUF2_DMA_CONTIG MTK_IOMMU
COMPAT MTK_ION_COMPAT MTK_GED_COMPAT MTK_VCODEC_COMPAT
""".split()
MODULES = """
DRM_PVR_MTK_DDK MTK_CONN_BTIF MTK_CONN_WMT MTK_CONN_WLAN_CHRDEV MTK_CONN_WLAN_GEN4M
MTK_CONN_BT CRC8 SND_SOC_AW88395_LIB SND_SOC_AW87390
""".split()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path, limit):
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, f'{path.name} too large')
    return data


def check_config(data):
    lines = data.decode('utf-8').splitlines()
    require('# Linux/arm64 7.3.10 Kernel Configuration' in lines, 'wrong config release')
    options = {}
    for line in lines:
        if line.startswith('# CONFIG_') and line.endswith(' is not set'):
            key, value = line[2:-11], 'n'
        elif line.startswith('CONFIG_'):
            key, _, value = line.partition('=')
        else:
            continue
        require(key not in options, f'duplicate {key}')
        options[key] = value
    expected = {key: 'y' for key in FEATURES}
    expected.update({key: 'm' for key in MODULES})
    expected['LOCALVERSION'] = '"-android17-0-r1-itskenny0"'
    for key, value in expected.items():
        require(options.get('CONFIG_' + key) == value, f'expected CONFIG_{key}={value}')


def check_image(data, config):
    decoder = zlib.decompressobj(31)
    image = decoder.decompress(data, LIMIT + 1)
    require(len(image) <= LIMIT, 'expanded Image too large')
    require(decoder.eof and not decoder.unused_data, 'incomplete gzip or trailing data')
    require(len(image) >= 64 and image[56:60] == b'ARMd', 'invalid ARM64 Image header')
    size, flags = struct.unpack_from('<QQ', image, 16)
    require(len(image) <= size <= LIMIT and not flags & 1, 'invalid Image size or endianness')
    require(b'Linux version ' + VERSION.encode() + b' ' in image, 'wrong kernel banner')
    start = image.find(b'IKCFG_ST')
    require(start >= 0, 'missing embedded config')
    block = image[start + 8:start + 8 + (1 << 20)]
    embedded = zlib.decompressobj(31)
    decoded = embedded.decompress(block, (1 << 20) + 1)
    require(embedded.eof and embedded.unused_data.startswith(b'IKCFG_ED')
            and decoded == config, 'invalid or mismatched embedded config')
    return len(image)


def check_dtb(data):
    magic, total, start, strings, reserve, version, compat, _, names, length = (
        struct.unpack_from('>10I', data))
    require(magic == 0xd00dfeed and total == len(data) and version == 17 and compat == 16
            and reserve == 40 and start % 4 == 0 and length % 4 == 0
            and start + length == strings and strings + names == total, 'invalid DTB header')
    pos = reserve
    while pos + 16 <= start:
        entry = data[pos:pos + 16]
        pos += 16
        if not any(entry):
            break
    else:
        raise ValueError('invalid DTB reservations')

    def word():
        nonlocal pos
        require(pos + 4 <= strings, 'truncated DTB structure')
        value, = struct.unpack_from('>I', data, pos)
        pos += 4
        return value

    stack = []
    nodes = {}
    while True:
        token = word()
        if token == 1:
            end = data.index(b'\0', pos, strings)
            name = data[pos:end]
            pos = (end + 4) & ~3
            require(bool(name) == bool(stack) and b'/' not in name and len(stack) < 64,
                    'invalid DTB node')
            path = stack[-1] + (name,) if stack else ()
            require(path not in nodes, 'duplicate DTB node')
            nodes[path] = {}
            stack.append(path)
        elif token == 2:
            require(stack, 'unexpected DTB node end')
            stack.pop()
        elif token == 3:
            size, offset = word(), word()
            require(stack and offset < names and pos + size <= strings, 'invalid DTB property')
            name = data[strings + offset:data.index(b'\0', strings + offset)]
            props = nodes[stack[-1]]
            require(name and name not in props, 'invalid or duplicate DTB property')
            props[name] = data[pos:pos + size]
            pos += (size + 3) & ~3
        elif token == 9:
            require(not stack and pos == strings and () in nodes, 'invalid DTB end')
            break
        else:
            require(token == 4, 'unknown DTB token')

    require(nodes[()].get(b'compatible') == b'rabbit,r1\0mediatek,mt6765\0', 'wrong DTB board')
    enabled = set()
    critical = False
    for path, props in nodes.items():
        if any(nodes[path[:i]].get(b'status', b'okay\0') not in (b'okay\0', b'ok\0')
               for i in range(len(path) + 1)):
            continue
        compatible = props.get(b'compatible', b'')
        require(not compatible or compatible.endswith(b'\0'), 'invalid compatible property')
        enabled.update(compatible.split(b'\0'))
        if (len(path) == 4 and path[0] == b'thermal-zones' and path[2] == b'trips'
                and props.get(b'type') == b'critical\0' and len(props.get(b'temperature', b'')) == 4):
            critical = True
    for device in (b'mediatek,mt6765-wdt', b'mediatek,mt6765-thermal', b'mediatek,mt6765-spm-sleep',
                   b'mediatek,mt6357-gauge', b'mediatek,mt6370-charger', b'rabbit,r1-charging-policy',
                   b'ocs,och1970'):
        require(device in enabled, f'missing enabled {device.decode()}')
    require(critical, 'missing critical thermal trip')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    try:
        config = read(args.directory / 'kernel.config', 1 << 20)
        check_config(config)
        check_dtb(read(args.directory / 'mt6765-rabbit-r1.dtb', 2 << 20))
        size = check_image(read(args.directory / 'Image.gz', LIMIT), config)
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        parser.error(str(exc))
    print(f'PASS R1 config, raw DTB and ARM64 Image.gz ({size} bytes expanded)')


if __name__ == '__main__':
    main()
