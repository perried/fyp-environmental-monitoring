"""Explicit first-time provisioning for the VERIFIED default 4 MiB ESP32 layout.
Never invoked by firmware/startup. Back up the filesystem before initializing it.
"""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parent
TOOLS=Path(os.environ.get('LOCALAPPDATA',''))/'Arduino15/packages/esp32/tools'
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--port',help='Optional COM port; omit to build the empty image only')
p.add_argument('--initialize-empty-filesystem',action='store_true',help='Explicitly allow replacing filesystem contents, retaining a raw backup')
p.add_argument('--mklittlefs',type=Path)
p.add_argument('--esptool',type=Path)
a=p.parse_args()
if a.port and not a.initialize_empty_filesystem:p.error('Writing requires --initialize-empty-filesystem; existing pending alerts would be erased.')
def tool(explicit,folder,name):
 if explicit:return explicit
 found=list((TOOLS/folder).glob('*/'+name))
 if len(found)!=1:p.error(f'Pass an explicit tool path; found {len(found)} matches for {name}')
 return found[0]
output=ROOT/'evaluation/objective2';output.mkdir(parents=True,exist_ok=True)
image=output/'empty-littlefs.bin'
with tempfile.TemporaryDirectory() as empty:
 subprocess.run([str(tool(a.mklittlefs,'mklittlefs','mklittlefs.exe')),'-c',empty,'-b','4096','-p','256','-s',str(0x160000),str(image)],check=True)
print('Built empty LittleFS image for default.csv: offset 0x290000, length 0x160000. Verify your board layout before writing.')
if a.port:
 from datetime import datetime
 backup=output/('filesystem-before-init-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.bin')
 executable=str(tool(a.esptool,'esptool_py','esptool.exe'))
 subprocess.run([executable,'--chip','esp32','--port',a.port,'read-flash','0x290000','0x160000',str(backup)],check=True)
 subprocess.run([executable,'--chip','esp32','--port',a.port,'write-flash','0x290000',str(image)],check=True)
 print('Initialized LittleFS. Previous contents backed up to',backup)
