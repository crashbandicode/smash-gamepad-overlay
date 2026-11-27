"""Is every textured-skin pane drawn at its texture's own size? One texel per screen pixel means no resampling.

    python3 tools/skin_scale_check.py [--repo <tree>] [--blob <skin blob>]

Reads the skin tables of a source tree (`src/skin.rs`, `src/skin_crisp.rs`), the P1-parts placement scale
(`crates/sgpo-ui-cache-metadata/src/placement.rs`) and a skin blob (`SGPOSKN1` or `SGPOSKN2`), and prints, per
pane, the texels per output pixel at 1080p (docked) and 720p (handheld). Exit 1 unless every value is exactly 1.

A skin marked `crisp: true` is drawn at scale 1 (`sgpo_ui_cache_metadata::crisp`); any other textured skin at
the placement's scale times its `root_scale`. A `@720` skin's panes are only shown at 720p and the others only
at 1080p when the skin has a 720p variant; a skin without variants is shown at both heights.
"""
import argparse
import re
import struct
import sys
from pathlib import Path

HEIGHTS = (1080, 720)


def read_blob(blob):
    """(pane name, pane size, texels the pane shows) for every pane of a v1 or v2 blob."""
    magic = blob[:8]
    pics, pic_len, mat_len, texmap = struct.unpack_from('<HHHH', blob, 8)
    if magic == b'SGPOSKN1':
        mats = textures = pics
    elif magic == b'SGPOSKN2':
        mats, textures = struct.unpack_from('<HH', blob, 28)
    else:
        raise SystemExit('not a skin blob')
    at = 0x20 + 32 * textures
    pic_at, mat_at = at, at + pic_len * pics
    brti_at = mat_at + mat_len * mats
    out = []
    for k in range(pics):
        pic = blob[pic_at + pic_len * k:pic_at + pic_len * (k + 1)]
        name = pic[0x0C:0x24].split(b'\0')[0].decode()
        width, height = struct.unpack_from('<2f', pic, 0x4C)
        material, sets = struct.unpack_from('<HB', pic, 0x64)
        u = struct.unpack_from('<8f', pic, 0x68) if sets else (0, 0, 1, 0, 0, 1, 1, 1)
        texture, = struct.unpack_from('<H', blob, mat_at + mat_len * material + texmap)
        tex_w, tex_h = struct.unpack_from('<ii', blob, brti_at + 0xA0 * texture + 0x24)
        texels = (abs(u[2] - u[0]) * tex_w, abs(u[5] - u[1]) * tex_h)
        out.append((name, (width, height), texels, (tex_w, tex_h)))
    return out


def skins(repo):
    """Each textured skin of the tree: name, draw scale, whether it has or is a 720p variant, and its pane names."""
    source = (repo / 'src' / 'skin.rs').read_text()
    crisp_path = repo / 'src' / 'skin_crisp.rs'
    tables_source = source + (crisp_path.read_text() if crisp_path.exists() else '')
    placement = (repo / 'crates' / 'sgpo-ui-cache-metadata' / 'src' / 'placement.rs').read_text()
    parts_scale = float(re.search(r'\(HudPart::P1Parts, false\) => at\([^,]+,[^,]+,\s*([0-9.]+)\)', placement).group(1))
    constants = {m.group(1): float(m.group(2)) for m in re.finditer(r'const (\w+): f32 = ([0-9.]+);', source)}
    tables = {m.group(1): re.findall(r'b"(\w+)\\0"', m.group(2))
              for m in re.finditer(r'const (\w+): \[SkinElement; \d+\] = \[(.*?)\n\];', tables_source, re.S)}
    out = []
    for block in re.finditer(r'BuiltInSkin = BuiltInSkin \{(.*?)\n\};', source, re.S):
        body = block.group(1)
        name = re.search(r'name: "([^"]+)"', body).group(1)
        table = re.search(r'elements: &(\w+)', body).group(1)
        scale = re.search(r'root_scale: ([\w.]+)', body).group(1)
        root_scale = constants[scale] if scale in constants else float(scale)
        crisp = re.search(r'crisp: true', body) is not None
        variant = re.search(r'handheld: Some', body) is not None
        out.append({'name': name, 'scale': 1.0 if crisp else parts_scale * root_scale, 'crisp': crisp,
                    'heights': (720,) if name.endswith('@720') else (1080,) if variant or crisp else HEIGHTS,
                    'panes': set(tables[table])})
    return out


def check(repo, blob):
    """Rows (pane, skin, height, pane size, draw scale, texels per pixel x and y) and whether all are exactly 1."""
    table = skins(repo)
    rows, exact = [], True
    for pane, size, texels, _ in read_blob(blob):
        owners = [s for s in table if pane in s['panes']]
        if not owners:
            raise SystemExit(f'pane {pane} is in the blob but in no skin table of {repo}')
        for skin in owners:
            for height in skin['heights']:
                drawn = [side * skin['scale'] * height / 1080 for side in size]
                ratio = [texels[axis] / drawn[axis] for axis in (0, 1)]
                exact = exact and all(abs(r - 1.0) < 1e-4 for r in ratio)
                rows.append((pane, skin['name'], height, size, skin['scale'], ratio))
    return rows, exact


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    here = Path(__file__).resolve().parent.parent
    parser.add_argument('--repo', type=Path, default=here)
    parser.add_argument('--blob', type=Path)
    args = parser.parse_args(argv)
    blob = (args.blob or args.repo / 'assets' / 'skins' / 'sgpo-skins.bin').read_bytes()
    rows, exact = check(args.repo, blob)
    print(f'{"pane":26s} {"skin":28s} {"out":>5s} {"pane size":>13s} {"scale":>6s} {"texels per pixel":>17s}')
    for pane, skin, height, size, scale, ratio in rows:
        print(f'{pane:26s} {skin:28s} {height:4d}p {size[0]:6.0f}x{size[1]:<6.0f} {scale:6.3f} '
              f'{ratio[0]:8.3f} {ratio[1]:8.3f}')
    worst = max(max(r[5]) for r in rows)
    print(f'{len(rows)} pane draws; worst {worst:.3f} texels per pixel; '
          + ('every texture is drawn at its own size' if exact else 'FAIL: textures are resampled'))
    return 0 if exact else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
