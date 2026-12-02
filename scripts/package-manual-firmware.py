"""Package already-built ESP32 images from PlatformIO envdump. NO Serial access.

Run envdump after building. Offsets and dependency paths come from that output.
"""
import argparse
import ast
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys


def value(section, key):
    match=re.search(r"'"+re.escape(key)+r"':\s*('(?:[^'\\]|\\.)*')", section)
    if not match:
        raise ValueError(f'Missing scalar {key}')
    return ast.literal_eval(match[1])


def partitions(data):
    rows=[]
    verified=False
    for start in range(0,len(data),32):
        entry=data[start:start+32]
        if entry[:2]==b'\xeb\xeb':
            if entry[16:]!=hashlib.md5(data[:start]).digest():
                raise ValueError('Partition table MD5 mismatch')
            verified=True
            break
        if entry[:2]==b'\xff\xff':
            break
        magic,kind,subtype,offset,size,label,flags=struct.unpack('<HBBII16sI',entry)
        if magic!=0x50aa:
            raise ValueError('Invalid partition entry')
        rows.append(dict(name=label.rstrip(b'\0').decode(),type=kind,subtype=subtype,
                         offset=hex(offset),size=hex(size),end_exclusive=hex(offset+size),flags=flags))
    if not verified:
        raise ValueError('Partition MD5 marker is missing')
    return rows


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--envdump',required=True,type=Path)
    ap.add_argument('--build-log',required=True,type=Path)
    ap.add_argument('--out',required=True,type=Path)
    args=ap.parse_args()
    root=Path(__file__).resolve().parents[1]
    args.out.mkdir(parents=True,exist_ok=False)
    text=args.envdump.read_text(encoding='utf-8-sig')
    manifest=dict(package_version='manual-'+datetime.now(timezone(timedelta(hours=7))).strftime('%Y%m%d-%H%M%S%z'),
                  git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),
                  git_dirty=True,build_only=True,uploaded=False,full_flash_backup_verified=False,
                  physical_board_last_observed=dict(chip='ESP32-D0WD-V3 revision 3.1',flash_bytes=4194304,port='COM5'),
                  environments={})
    for name in ('sensor_simulation','sensor_logger'):
        section=text.split(f'Processing {name} (',1)[1].split('Processing ',1)[0]
        match=re.search(r"'FLASH_EXTRA_IMAGES':\s*(\[.*?\]),\s*\n",section,re.S)
        if not match:
            raise ValueError('Missing FLASH_EXTRA_IMAGES')
        images=ast.literal_eval(match[1])
        app_offset=value(section,'ESP32_APP_OFFSET')
        app=Path(value(section,'PROJECT_BUILD_DIR'))/name/'firmware.bin'
        images.append((app_offset,str(app)))
        uploader=Path(value(section,'UPLOADER'))
        folder=args.out/name;folder.mkdir()
        entries=[]
        for address,source in images:
            source=Path(source)
            dest=folder/source.name
            shutil.copy2(source,dest)
            entries.append(dict(offset=address,file=dest.name,size=dest.stat().st_size,
                                sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),build_source=str(source)))
        shutil.copy2(value(section,'PARTITIONS_TABLE_CSV'),folder/'partitions.csv')
        decoded=partitions((folder/'partitions.bin').read_bytes())
        (folder/'partitions-decoded.json').write_text(json.dumps(decoded,indent=2),encoding='utf-8')
        flags_match=re.search(r"'UPLOADERFLAGS':\s*(\[.*?\]),\s*\n",section,re.S)
        flags=ast.literal_eval(flags_match[1])
        flash_size=flags[flags.index('--flash_size')+1]
        mode=value(section,'BOARD_FLASH_MODE')
        frequency=int(value(section,'BOARD_F_FLASH').rstrip('L'))
        merged=folder/f'{name}-merged-0x0.bin'
        command=[sys.executable,str(uploader),'--chip',value(section,'BOARD_MCU'),'merge_bin',
                 '--output',str(merged),'--flash_mode',mode,'--flash_freq',f'{frequency//1000000}m','--flash_size',flash_size]
        for entry in entries:
            command.extend([entry['offset'],str(folder/entry['file'])])
        result=subprocess.run(command,text=True,capture_output=True,check=True)
        (folder/'merge.log').write_text(result.stdout+result.stderr,encoding='utf-8')
        merged_bytes=merged.read_bytes()
        for entry in entries:
            offset=int(entry['offset'],16)
            if merged_bytes[offset:offset+entry['size']] != (folder/entry['file']).read_bytes():
                raise ValueError(f'Merged payload mismatch: {name}/{entry["file"]}')
        # Verify actual application fits the application partition from binary.
        apppart=next(p for p in decoded if p['type']==0 and int(p['offset'],16)==int(app_offset,16))
        if app.stat().st_size>int(apppart['size'],16):
            raise ValueError('Application exceeds partition')
        if len(merged_bytes)>4194304:
            raise ValueError('Merged image exceeds 4MB board')
        info=[]
        for filename in ('bootloader.bin','firmware.bin'):
            result=subprocess.run([sys.executable,str(uploader),'--chip','esp32','image_info','--version','2',str(folder/filename)],text=True,capture_output=True,check=True)
            info.append(result.stdout+result.stderr)
        (folder/'image-info.txt').write_text('\n'.join(info),encoding='utf-8')
        (folder/'flash-files.args').write_text('\n'.join(f'{e["offset"]} {e["file"]}' for e in entries)+'\n',encoding='ascii')
        record=dict(board=value(section,'BOARD'),chip=value(section,'BOARD_MCU'),flash_mode=mode,flash_frequency_hz=frequency,
                    flash_size=flash_size,runtime_baud=921600,files=entries,partitions=decoded,
                    partition_csv_build_source=value(section,'PARTITIONS_TABLE_CSV'),uploader_build_source=str(uploader),
                    merged=dict(file=merged.name,offset='0x0',size=len(merged_bytes),sha256=hashlib.sha256(merged_bytes).hexdigest()),
                    merged_verified_against_all_inputs=True)
        manifest['environments'][name]=record
    # Capture source identities without claiming a clean Git revision.
    manifest['source_sha256']={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((root/'firmware').rglob('*'))
        if p.is_file() and (p.parent==root/'firmware' and p.name=='platformio.ini'
                           or (p.suffix in ('.cpp','.hpp') and '.pio' not in p.parts and '.venv' not in p.parts))}
    (args.out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    shutil.copy2(args.envdump,args.out/'platformio-envdump.txt')
    shutil.copy2(args.build_log,args.out/'build.log')
    shutil.copy2(root/'firmware/platformio.ini',args.out/'platformio.ini.snapshot')
    print(json.dumps(dict(package=str(args.out),version=manifest['package_version'],environments={k:v['merged'] for k,v in manifest['environments'].items()}),indent=2))


if __name__=='__main__':
    main()
