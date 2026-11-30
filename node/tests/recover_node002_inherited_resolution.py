"""Offline, evidence-preserving recovery for the identified NODE002 inherited ID.

Never opens a device or changes the production database. Requires a full backup;
extracts LittleFS, validates both checkpoint CRCs, and builds a candidate image.
The foreign resolution and inherited episode references are archived, not
represented as delivered. NODE002's own events and episodes remain unchanged.
"""
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import struct
import subprocess
import zlib

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'node/evaluation/integration/node002-recovery'
TOOL = Path('C:/Users/perie/AppData/Local/Arduino15/packages/esp32/tools/mklittlefs/4.0.2-db0513a/mklittlefs.exe')
FOREIGN = 'A-1b50927a9fdeb36cea42789e68a6599c'
PREFIX, EVENT = 328, 723  # ESP32 Journal active[4] ABI; Event has byte alignment.


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(*args):
    # This Windows mklittlefs build prepends './' to unpack destinations.
    # Give it relative workspace paths rather than drive-qualified paths.
    values = [str(x.relative_to(OUT)) if isinstance(x, Path) else str(x) for x in args]
    subprocess.run([str(TOOL), *values], cwd=OUT, check=True)


def decode(path):
    raw = path.read_bytes()
    magic, generation, size, checksum = struct.unpack_from('<IIII', raw)
    assert magic == 0x43454D34 and size == len(raw) - 16
    assert (zlib.crc32(raw[:12] + raw[16:]) ^ 0xFFFFFFFF) == checksum
    body = raw[16:]
    version, count = struct.unpack_from('<II', body)
    assert version == 4 and count <= 32 and size == PREFIX + count * EVENT
    entries = []
    for i in range(count):
        chunk = body[PREFIX + i * EVENT:PREFIX + (i + 1) * EVENT]
        identifier = chunk[:81].split(b'\0', 1)[0].decode()
        payload = json.loads(chunk[81:721].split(b'\0', 1)[0])
        assert payload['message_id'] == identifier and chunk[721] in (1, 2, 3) and chunk[722] == 1
        entries.append((chunk, payload))
    return generation, body, entries


def main():
    image = (OUT / 'full-before.bin').read_bytes()
    assert len(image) == 0x400000
    partitions = []
    for at in range(0x8000, 0x9000, 32):
        magic, typ, subtype, offset, size, label, flags = struct.unpack_from('<HBBII16sI', image, at)
        if magic != 0x50AA:
            break
        partitions.append(dict(type=typ, subtype=subtype, offset=offset, size=size,
                               label=label.rstrip(b'\0').decode()))
    fs = next(p for p in partitions if p['label'] == 'spiffs')
    assert (fs['offset'], fs['size']) == (0x290000, 0x160000)
    with sqlite3.connect(f'file:{ROOT / "backend/data/cems.sqlite3"}?mode=ro', uri=True) as db:
        owner = db.execute('SELECT node_id FROM alert WHERE alert_id=?', (FOREIGN,)).fetchone()
    assert owner == ('NODE001',), 'Foreign ownership must be independently established'
    original_fs = image[fs['offset']:fs['offset'] + fs['size']]
    (OUT / 'filesystem-before.bin').write_bytes(original_fs)
    original = OUT / 'files-before'
    candidate = OUT / 'files-candidate-v2'
    assert not candidate.exists(), 'Refusing to overwrite prior recovery evidence'
    if not original.exists() or not any(original.iterdir()):
        original.mkdir(exist_ok=True)
        run('-u', original, '-b', 4096, '-p', 256, '-s', fs['size'], OUT / 'filesystem-before.bin')
    banks = [(i, decode(original / f'alerts{i}.bin')) for i in range(2) if (original / f'alerts{i}.bin').exists()]
    assert banks
    current, (generation, body, entries) = banks[0]
    for index, decoded in banks[1:]:
        delta = (decoded[0] - generation) & 0xFFFFFFFF
        if 0 < delta < 0x80000000:
            current, (generation, body, entries) = index, decoded
    removed = [p for _, p in entries if p.get('alert_id') == FOREIGN]
    assert len(removed) == 1 and removed[0]['message_type'] == 'resolution'
    assert removed[0]['node_id'] == 'NODE002' and removed[0]['message_id'] == FOREIGN + '-close'
    kept = [(chunk, p) for chunk, p in entries if p.get('alert_id') != FOREIGN]
    assert all(p['node_id'] == 'NODE002' for _, p in kept), 'Additional foreign envelopes require separate review'
    # Independently identify inherited episode references, including inactive IDs.
    active = []
    foreign_active = []
    for i in range(4):
        level = struct.unpack_from('<I', body, 8 + i * 80)[0]
        identifier = body[12 + i * 80:77 + i * 80].split(b'\0', 1)[0].decode()
        active.append(dict(index=i, level=level, alert_id=identifier))
        with sqlite3.connect(f'file:{ROOT / "backend/data/cems.sqlite3"}?mode=ro', uri=True) as db:
            known = db.execute('SELECT node_id FROM alert WHERE alert_id=?', (identifier,)).fetchone()
        if known and known[0] != 'NODE002':
            assert known[0] == 'NODE001' and i in (0, 3), 'Unexpected foreign state requires review'
            assert not any(p.get('alert_id') == identifier for _, p in kept)
            foreign_active.append({**active[-1], 'original_owner': known[0]})
    shutil.copytree(original, candidate)
    newbody = bytearray(body[:PREFIX])
    struct.pack_into('<I', newbody, 4, len(kept))
    for entry in foreign_active:
        start = 8 + entry['index'] * 80
        newbody[start:start + 80] = bytes(80)
    newbody.extend(b''.join(chunk for chunk, _ in kept))
    header = struct.pack('<III', 0x43454D34, (generation + 1) & 0xFFFFFFFF, len(newbody))
    checksum = zlib.crc32(header + newbody) ^ 0xFFFFFFFF
    target = candidate / f'alerts{1-current}.bin'
    target.write_bytes(header + struct.pack('<I', checksum) + newbody)
    decoded = decode(target)
    assert decoded[2] == kept
    for i in range(4):
        if i not in [x['index'] for x in foreign_active]:
            start = 8 + i * 80
            assert decoded[1][start:start + 80] == body[start:start + 80]
    (OUT / 'quarantined-state-v2.json').write_text(json.dumps(dict(reason='Inherited NODE001 alert identity on NODE002',
        original_alert_owner=owner[0], events=removed, episode_references=foreign_active,
        treated_as_delivered=False), indent=2))
    run('-c', candidate, '-a', '-b', 4096, '-p', 256, '-s', fs['size'], OUT / 'filesystem-candidate-v2.bin')
    verify = OUT / 'files-roundtrip-v2'
    verify.mkdir()
    run('-u', verify, '-b', 4096, '-p', 256, '-s', fs['size'], OUT / 'filesystem-candidate-v2.bin')
    expected = {str(p.relative_to(candidate)): p.read_bytes() for p in candidate.rglob('*') if p.is_file()}
    actual = {str(p.relative_to(verify)): p.read_bytes() for p in verify.rglob('*') if p.is_file()}
    assert actual == expected
    report = dict(backup_bytes=len(image), backup_sha256=digest(image), partitions=partitions,
        filesystem=fs, original_bank=current, original_generation=generation,
        queue_before=len(entries), queue_after=len(kept), preserved_entries=[p for _, p in kept],
        active_episodes_before=active, quarantined_episode_references=foreign_active,
        node002_episode_state_preserved=True,
        quarantined_ids=[p['message_id'] for p in removed], all_other_file_contents_preserved=True,
        candidate_sha256=digest((OUT / 'filesystem-candidate-v2.bin').read_bytes()),
        firmware_and_nvs_write_required=False, device_written=False)
    (OUT / 'candidate-verification-v2.json').write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ('backup_bytes', 'backup_sha256', 'queue_before', 'queue_after', 'quarantined_ids')}))


if __name__ == '__main__':
    main()
