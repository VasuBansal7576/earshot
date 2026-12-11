"""Compile the core and unit tests with ASan + UBSan in an isolated output dir."""
from pathlib import Path
import subprocess
root=Path(__file__).resolve().parents[1]
out=root/'out/sanitized';out.mkdir(exist_ok=True)
modules=['safety','limiter','fit','ladder','mixer','pipeline','adapter']
flags=['-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-pedantic','-fsanitize=address,undefined','-fno-omit-frame-pointer','-I'+str(root)]
objects=[]
for name in modules:
    obj=out/(name+'.o');subprocess.run(['clang',*flags,'-c',str(root/(name+'.c')),'-o',str(obj)],check=True);objects.append(str(obj))
for name in modules:
    binary=out/('test_'+name)
    subprocess.run(['clang',*flags,str(root/'tests'/('test_'+name+'.c')),*objects,'-lm','-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
print('ASan + UBSan PASS all 7 unit tests',flush=True)
