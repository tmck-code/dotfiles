import sys
sys.path.insert(0, '/data/data/com.termux/files/usr/tmp')
import tiq
for cmd in ['S','R','C','L']:
    p, st = tiq.cmd_wait(cmd, 800)
    print(f"{cmd}: reply={p.hex() if p else None} state={st}")
