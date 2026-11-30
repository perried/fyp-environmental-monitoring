"""Authorized NODE001 backup / isolated bandwidth experiment / exact app restoration.
No production database changes. Run only with the explicitly identified COM port.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import threading
import time
import urllib.request

import paho.mqtt.client as mqtt
import serial

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'node/evaluation/objective3/device'
ESP = Path.home() / 'AppData/Local/Arduino15/packages/esp32/tools/esptool_py/5.3.1/esptool.exe'
BASE = 'fyp/objective3/NODE001_P3_BENCH/'


def save(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2), encoding='utf-8')


def tool(port, name, *args, after='hard-reset', before='no-reset'):
    command = [str(ESP), '--port', port, '--baud', '460800', '--before', before, '--after', after, *map(str, args)]
    with (OUT / name).open('w', encoding='utf-8') as log:
        subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=180)


def serial_open(port):
    link = serial.Serial(port=None, baudrate=115200, timeout=.2)
    link.dtr = False
    link.rts = False
    link.port = port
    link.open()
    return link


def snapshot(name):
    with urllib.request.urlopen('http://127.0.0.1:8765/api/snapshot', timeout=10) as response:
        data = json.load(response)
    save(name, data)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', required=True)
    parser.add_argument('--backup-only', action='store_true')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.backup_only:
        backup = OUT / 'node001-full-before.bin'
        if backup.exists():
            raise RuntimeError('Refusing to overwrite the original flash backup')
        snapshot('before-snapshot.json')
        with serial_open(args.port) as link, (OUT / 'before-serial.log').open('wb') as log:
            until = time.monotonic()+8
            while time.monotonic()<until:
                log.write(link.read(4096))
        tool(args.port, 'backup.log', 'read-flash', '0', '0x400000', backup, after='no-reset')
        image = backup.read_bytes()
        if len(image) != 4194304:
            raise RuntimeError('Incomplete backup')
        partitions=[]
        for at in range(0x8000, 0x9000, 32):
            magic, typ, subtype, offset, size, label, flags = struct.unpack_from('<HBBII16sI',image,at)
            if magic != 0x50aa:
                break
            partitions.append(dict(type=typ, subtype=subtype, offset=offset, size=size,
                                   label=label.rstrip(b'\0').decode(), flags=flags))
        apps = [p for p in partitions if p['type']==0]
        # The documented factory/OTA0 layout is required; do not guess an active OTA slot.
        if len(apps)!=2 or apps[0]['offset']!=0x10000 or apps[0]['size']!=0x140000:
            raise RuntimeError(f'Unexpected partition layout; inspect before flashing: {partitions}')
        app=apps[0]
        original = image[app['offset']:app['offset']+app['size']]
        known=(ROOT/'node/build-clock-sync/EnvironmentalMonitor.ino.bin').read_bytes()
        if not original.startswith(known):
            raise RuntimeError('Current application does not match documented restored production image')
        (OUT/'restore-app.bin').write_bytes(original)
        save('backup-verification.json',dict(backup_bytes=len(image),
             backup_sha256=hashlib.sha256(image).hexdigest(),partitions=partitions,
             original_app_matches_production=True, app=app,
             restore_sha256=hashlib.sha256(original).hexdigest()))
        print('BACKUP_VERIFIED',flush=True)
        return

    info=json.loads((OUT/'backup-verification.json').read_text())
    backup=(OUT/'node001-full-before.bin').read_bytes()
    restore=OUT/'restore-app.bin'
    if hashlib.sha256(backup).hexdigest()!=info['backup_sha256'] or hashlib.sha256(restore.read_bytes()).hexdigest()!=info['restore_sha256']:
        raise RuntimeError('Backup checksum changed')
    app=info['app']
    bench=ROOT/'node/build-objective3/Objective3Bench.ino.bin'
    if bench.stat().st_size>app['size']:
        raise RuntimeError('Bench exceeds the application partition')
    ready=threading.Event()
    observed=[]
    active=['none']
    wire=(OUT/'wire.jsonl').open('w',encoding='utf-8')
    client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='objective3-observer')
    client.on_connect=lambda c,*_:c.subscribe(BASE+'#',qos=0)
    client.on_subscribe=lambda *_:ready.set()
    def receive(c,u,msg):
        record=dict(trial=active[0],received_unix=time.time(),topic=msg.topic,
                    payload=msg.payload.decode(),payload_bytes=len(msg.payload))
        observed.append(record)
        wire.write(json.dumps(record)+'\n');wire.flush()
    client.on_message=receive
    client.connect('127.0.0.1',1883);client.loop_start()
    if not ready.wait(10):
        raise RuntimeError('Observer subscription not ready')
    mutated=False
    try:
        mutated=True # A partial failed upload also requires restoration.
        tool(args.port,'upload-bench.log','write-flash',hex(app['offset']),bench)
        with serial_open(args.port) as link, (OUT/'serial.log').open('w',encoding='utf-8') as log:
            for trial, command in [('ramp',b'r'),('flat',b'f')]:
                active[0]=trial
                time.sleep(5)
                link.reset_input_buffer()
                link.write(command)
                deadline=time.monotonic()+630
                complete=False
                while time.monotonic()<deadline:
                    line=link.readline().decode(errors='replace')
                    if line:
                        log.write(line);log.flush();print(line.rstrip(),flush=True)
                    if line.startswith(f'P3,END,{trial},'):
                        if 'valid=1' not in line:
                            raise RuntimeError(f'Invalid device timing/transport in {trial}')
                        complete=True
                        break
                if not complete:
                    raise RuntimeError(f'Device {trial} timeout')
                time.sleep(2)
    finally:
        client.disconnect();client.loop_stop();wire.close()
        if mutated:
            print('RESTORING_PRODUCTION',flush=True)
            helper=ROOT/'node/tests/restore_objective3_single_session.py'
            esp_python=Path('C:/Espressif/tools/python/v6.0.1/venv/Scripts/python.exe')
            def restore_once(before,logname):
                with (OUT/logname).open('w',encoding='utf-8') as log:
                    subprocess.run([str(esp_python),str(helper),'--port',args.port,'--before',before],
                                   stdout=log,stderr=subprocess.STDOUT,check=True,timeout=300)
            try:
                restore_once('default-reset','restore-single-session.log')
            except subprocess.CalledProcessError:
                print('RESTORE_NEEDS_DOWNLOAD_MODE: hold BOOT, tap EN, release BOOT; waiting for restore-ready.flag',flush=True)
                flag=OUT/'restore-ready.flag'
                while not flag.exists():time.sleep(1)
                restore_once('no-reset','restore-single-session-manual.log')
            # Read the whole device while still in the flasher. This verifies the exact
            # restored app AND unchanged NVS, alternate app, filesystem and partition table.
            after=OUT/'node001-full-restored.bin'
            restored=after.read_bytes()
            if restored!=backup:
                raise RuntimeError('Restored flash differs from the full pretest backup; inspect before declaring restoration')
            with serial_open(args.port) as link, (OUT/'restored-serial.log').open('wb') as log:
                until=time.monotonic()+20
                while time.monotonic()<until:
                    log.write(link.read(4096))
            snapshot('restored-snapshot.json')
            save('restoration.json',dict(application_restored=True,
                 verified_partition_bytes=app['size'],production_image_matches_pretest_backup=True,
                 filesystem_never_flashed=True,full_flash_byte_identical=True,
                 nvs_restored_from_backup=json.loads((OUT/'full-flash-restoration.json').read_text()).get('nvs_restored_from_backup',False),
                 restored_sha256=hashlib.sha256(restored).hexdigest(),finished_unix=time.time()))
            print('PRODUCTION_RESTORED_AND_HASH_VERIFIED',flush=True)


if __name__=='__main__':
    main()
