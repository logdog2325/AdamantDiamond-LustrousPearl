"""Every moved warp's height (2026-11-28): a zone's own script that moves one of its warps (pl_SetWarpEventPos, Black 2's
ObjInitWarpGPos) against the world's tile heights and, with --rom, against each ROM's bytes. Black 2 fires a warp only
within 2 units of the walker's height (ov012 CheckWarpPositionMatch), so a moved warp a level off never fires.

    PEARL_VERSION=platinum python3 b2tools/warp_heights_check.py [--rom NAME=ROM.nds ...] [--world-is-mine]

For each literal pl_SetWarpEventPos of the installed script files (sinnoh_story.generated(): Pearl's src/field_scripts, and
in a Platinum tree its generated files in their place): the file's y; the generator's rule (pearl_story.warp_event_y)
with this version's own converted heights (Platinum: platinum_events --heights) and with work/world's when they are this
version's world (the last build's, after its patches; stamped by sinnoh_world / sinnoh_rooms; --world-is-mine for a tree
built before the stamp); and each ROM's y (a/0/5/6 member = the file's number, command 0x1D8 (warp, x, y, z)). Exit 1 if
any differs.

Why: Platinum's generate steps took work/world's heights, which a Pearl or Diamond build had left as Pearl's: four zones'
moved warps 16 to 96 units off (Iron Island B3F, Acuity Lakefront, Mt. Coronet 6F and north 1F room 2) in Griseous
Platinum 1.0.1 and a first 1.1.1 build. pearl_story now takes Platinum's own (warp_planner), and guard() is the Platinum
build's own check (sinnoh_story.apply): the installed files against the heights that build just wrote, or it stops.
"""
import os, re, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import version  # noqa: E402

LINE = re.compile(r'^\s*pl_SetWarpEventPos\s+(\d+),\s*(\d+),\s*(\d+),\s*(-?\d+)\b')
WORLD_FILES = ('heights_overworld.json', 'heights_rooms.json', 'heights_overworld_low.json')   # (what the Planner reads)


def moved_warps():
    """[{num, file, line, zones, i, x, z, y}] of the installed script files' literal pl_SetWarpEventPos (i, x, z, y)."""
    import pearl_story
    from patches import sinnoh_story
    by_num = pearl_story.PearlData().zones_of_script_file()
    gen_s, _ = sinnoh_story.generated()
    rows = []
    for num, path in sorted(gen_s.items()):
        if num not in by_num:
            continue
        for ln, text in enumerate(open(path, encoding='utf-8'), 1):
            m = LINE.match(text)
            if m:
                i, x, z, y = map(int, m.groups())
                rows.append(dict(num=num, file=os.path.relpath(path, version.ROOT), line=ln, zones=by_num[num],
                                 i=i, x=x, z=z, y=y))
    return rows


def rule_ys(pl, row):
    """The y the generator's rule gives that warp with that Planner's heights (one per zone on the file)."""
    import pearl_story
    return sorted({pearl_story.warp_event_y(pl, zone, row['i'], row['x'], row['z']) for zone in row['zones']})


def nitro_file(rom, path):
    """The bytes of NitroFS file `path` (e.g. a/0/5/6) of a ROM image."""
    fnt, fat = struct.unpack_from('<I', rom, 0x40)[0], struct.unpack_from('<I', rom, 0x48)[0]
    did, parts = 0xF000, path.split('/')
    for k, part in enumerate(parts):
        off, fid = struct.unpack_from('<IH', rom, fnt + 8 * (did & 0xFFF))
        p, found = fnt + off, None
        while rom[p]:
            n = rom[p] & 0x7F
            name = rom[p + 1:p + 1 + n].decode('latin1')
            if rom[p] & 0x80:
                if name == part:
                    found = ('d', struct.unpack_from('<H', rom, p + 1 + n)[0]); break
                p += 3 + n
            else:
                if name == part:
                    found = ('f', fid); break
                fid += 1; p += 1 + n
        if found is None:
            raise SystemExit(f'{path}: no {part}')
        if found[0] == 'd':
            did = found[1]
        else:
            a, b = struct.unpack_from('<II', rom, fat + 8 * found[1])
            return rom[a:b]


def narc_members(d):
    o = struct.unpack_from('<H', d, 12)[0]
    size, n = struct.unpack_from('<IH', d, o + 4)
    fntb = o + size
    fimg = fntb + struct.unpack_from('<I', d, fntb + 4)[0] + 8
    return [d[fimg + a:fimg + b] for a, b in struct.iter_unpack('<II', d[o + 12:o + 12 + 8 * n])]


def rom_ys(members, row):
    """The ys of every 0x1D8 (warp i, x, y, z) with the row's i, x and z in the row's script file of a ROM."""
    d = members[row['num']] if row['num'] < len(members) else b''
    key = struct.pack('<HHH', 0x1D8, row['i'], row['x'])
    out, p = [], d.find(key)
    while p >= 0:
        y, z = struct.unpack_from('<hH', d, p + 6) if p + 10 <= len(d) else (None, None)
        if z == row['z']:
            out.append(y)
        p = d.find(key, p + 1)
    return sorted(set(out))


def own_planner():
    """A Planner with this version's own converted heights (Platinum), or None (Pearl and Diamond have none)."""
    from patches import sinnoh_events
    if not version.PLATINUM:
        return None
    import platinum_events
    return sinnoh_events.Planner(heights_dir=platinum_events.require_heights('warp_heights_check'))


def world_planner(assume=False):
    """A Planner with work/world's heights if they are this version's world, else None."""
    from patches import sinnoh_events
    if not assume and any(w != os.path.basename(version.WORLD_WORK) for w in version.world_heights_of(*WORLD_FILES)):
        return None
    return sinnoh_events.Planner()


def guard():
    """The Platinum build's check (sinnoh_story.apply, after sinnoh_world and sinnoh_rooms wrote this build's heights):
    every moved warp of the installed files at the height this build's own world gives it, or the build stops."""
    version.require_world_heights(*WORLD_FILES, why='the moved warps need this build\'s heights')
    pl = world_planner()
    rows = moved_warps()
    bad = [r for r in rows if r['y'] not in rule_ys(pl, r)]
    if bad:
        raise SystemExit('moved warps not at this build\'s heights (b2tools/warp_heights_check.py; regenerate with '
                         'pearl_story.py all after platinum_events.py --heights):\n' +
                         '\n'.join(f"  {r['file']}:{r['line']} warp {r['i']} ({r['x']}, {r['z']}) y {r['y']}, the world "
                                   f"gives {rule_ys(pl, r)}" for r in bad))
    return f'{len(rows)} moved warps at this build\'s heights'


def main(argv):
    roms = []
    for k, a in enumerate(argv):
        if a == '--rom':
            name, _, path = argv[k + 1].partition('=')
            roms.append((name, narc_members(nitro_file(open(path, 'rb').read(), 'a/0/5/6'))))
    own, world = own_planner(), world_planner('--world-is-mine' in argv)
    rows = moved_warps()
    head = ['file y'] + (['own heights'] if own else []) + (['work/world'] if world else []) + [n for n, _ in roms]
    print(f'{version.VERSION}: {len(rows)} moved warps (pl_SetWarpEventPos) in the installed script files; '
          f'columns: {", ".join(head)}' + ('' if world else ' (work/world is not this version\'s: left out)'))
    bad = 0
    for r in rows:
        cols = [[r['y']]] + ([rule_ys(own, r)] if own else []) + ([rule_ys(world, r)] if world else []) + \
               [rom_ys(m, r) for _, m in roms]
        ok = all(c == [r['y']] for c in cols)
        bad += not ok
        zs = '/'.join(str(z['id']) for z in r['zones'])
        print(f"{'ok  ' if ok else 'DIFF'} {os.path.basename(r['file'])}:{r['line']} zone {zs} warp {r['i']} "
              f"({r['x']}, {r['z']}): " + ' | '.join(','.join(map(str, c)) or '-' for c in cols))
    print(f'{len(rows) - bad} of {len(rows)} the same in every column' + (f'; {bad} DIFFER' if bad else ''))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
