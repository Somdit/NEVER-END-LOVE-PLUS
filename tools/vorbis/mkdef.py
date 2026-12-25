# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""A .def exporting every external ogg_/vorbis_/ov_ function defined in the objects of a directory (from dumpbin /symbols)."""
import os
import re
import subprocess
import sys

names = set()
d = sys.argv[1]
for f in sorted(os.listdir(d)):
    if not f.endswith('.obj'):
        continue
    out = subprocess.run(['dumpbin', '/nologo', '/symbols', os.path.join(d, f)],
                         stdout=subprocess.PIPE, universal_newlines=True).stdout
    for line in out.splitlines():
        if 'External' in line and 'UNDEF' not in line and '()' in line:
            m = re.search(r'\|\s+(\w+)', line)
            if m and m.group(1).startswith(('ogg_', 'vorbis_', 'ov_', 'oggpack_', 'oggpackB_')):
                names.add(m.group(1))
print('EXPORTS')
for n in sorted(names):
    print('    ' + n)
