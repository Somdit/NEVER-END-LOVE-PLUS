@rem NEVER END LOVE PLUS
@rem Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
@rem The terms of use are in LICENSE.md.
@rem DO NOT REMOVE THIS COPYRIGHT NOTICE
@echo off
cd /d "%~dp0"
if exist python\3.10\pythonw.exe if exist python\ui\PySide6\QtWidgets.pyd if exist tools\build\builder\builder.py goto start
echo Some files are missing.
echo Extract the whole zip file first, then start builder.bat in the extracted folder.
echo.
pause
exit /b 1
:start
set PYTHONHOME=
set PYTHONPATH=
start "" python\3.10\pythonw.exe -X utf8 -s tools\build\builder\builder.py
