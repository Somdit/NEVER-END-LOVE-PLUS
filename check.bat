@echo off
cd /d "%~dp0"
if not exist "python\3.10\python.exe" (echo Put check.bat beside builder.bat & pause & exit /b)
echo Working. Please wait until this window says DONE...
python\3.10\python.exe -X utf8 -c "import json,os,subprocess,sys; d=json.load(open(r'work\ingest\inputs.json',encoding='utf-8')); os.environ['LPAC_ROOT']=d['arcade']; f=open('log.txt','w',encoding='utf-8'); r=subprocess.call([sys.executable,'-u','-X','utf8','-X','faulthandler',r'tools\build\build_all.py','--release','--out',r'work\build\release'],stdout=f,stderr=subprocess.STDOUT); f.write('EXIT '+hex(r&0xffffffff)); f.close()"
echo DONE. Please send log.txt
pause
