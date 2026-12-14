"""Game pictures for the page (ribbons, nation flags, ship silhouettes, achievements, map backgrounds, commander portraits),
read from the user's OWN World of Warships install: bin/<newest build>/idx/gui.idx + res_packages/gui_*.pkg -> data/wows.
Nothing from the game is shipped with APE RADAR; this copies the pictures the game already has on this computer.
Usage: python3 extract_assets.py <ApeRadar_dir> <game_dir>     (skips files already there with the same size)"""
import os, sys, struct, zlib, json
A, G = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
OUT = os.path.join(A, 'data', 'wows')
build = max((b for b in os.listdir(os.path.join(G, 'bin')) if b.isdigit()), key=int)
IDX = os.path.join(G, 'bin', build, 'idx', 'gui.idx'); PKG = os.path.join(G, 'res_packages')
def read_idx(p):          # idx layout: header, then nodes (name, id, parent), files (node id, volume, offset, size), volumes (pkg names)
    b = open(p, 'rb').read(); base = 0x10
    if b[:4] != b'ISFP': raise SystemExit('not a game index: ' + p)
    nn, nf, nv = struct.unpack('<III', b[16:28]); pn, pf, pv = struct.unpack('<QQQ', b[32:56])
    nodes = {}
    for i in range(nn):
        o = base + pn + i * 32; ln, np_, nid, par = struct.unpack('<QQQQ', b[o:o + 32]); nodes[nid] = (b[o + np_:o + np_ + ln - 1].decode('utf-8', 'replace'), par)
    vols = {}
    for i in range(nv):
        o = base + pv + i * 24; ln, np_, vid = struct.unpack('<QQQ', b[o:o + 24]); vols[vid] = b[o + np_:o + np_ + ln - 1].decode()
    def path(nid):
        parts = []
        while nid in nodes: n, nid = nodes[nid]; parts.append(n)
        return '/'.join(reversed(parts))
    for i in range(nf):
        o = base + pf + i * 48; rid, vid, off, comp, size, crc, usize = struct.unpack('<QQQQIIQ', b[o:o + 48])
        yield path(rid), vols.get(vid), off, comp, size, usize
# game folder -> page folder
RULES = [('gui/ribbons/subribbons/', 'ribbons/subribbons/'), ('gui/ribbons/', 'ribbons/'), ('gui/nation_flags/small/', 'nation_flags/small/'),
         ('gui/ships_silhouettes/', 'sil/'), ('gui/achievements/', 'achievements/'), ('gui/maps_bg/', 'maps_bg/'), ('gui/game_loading/start_screen', 'game_loading/start_screen')]
def target(p):
    if p.startswith('gui/crew_commander/base/') and p.endswith('/base_0_0.png'): return 'crew_commander/base/' + p[len('gui/crew_commander/base/'):]
    for src, dst in RULES:
        if p.startswith(src) and '/' not in p[len(src):].strip('/') or (src.endswith('start_screen') and p.startswith(src)):
            return dst + p[len(src):]
    return None
n = skip = 0; fh = {}
for p, vol, off, comp, size, usize in read_idx(IDX):
    t = target(p)
    if not t or not vol: continue
    dst = os.path.join(OUT, *t.split('/'))
    if os.path.exists(dst) and os.path.getsize(dst) == usize: skip += 1; continue
    h = fh.get(vol) or fh.setdefault(vol, open(os.path.join(PKG, vol), 'rb'))
    h.seek(off); d = h.read(size)
    if comp and size != usize: d = zlib.decompress(d, -15)
    os.makedirs(os.path.dirname(dst), exist_ok=True); open(dst, 'wb').write(d); n += 1
json.dump({'build': build}, open(os.path.join(OUT, 'build.json'), 'w'))
print('game pictures: build', build, 'written', n, 'already there', skip)
