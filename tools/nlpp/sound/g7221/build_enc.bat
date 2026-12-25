@rem NEVER END LOVE PLUS
@rem Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
@rem The terms of use are in LICENSE.md.
@rem DO NOT REMOVE THIS COPYRIGHT NOTICE
@echo off
rem Builds nlpp_g7221_enc.dll (x64) - the G.722.1 / Annex C encoder - from libg722_1
rem sources in %LPDLC_WORK%\tools\g722_1 (fixed point, same configuration as build.bat).
call "%~dp0..\..\..\build\msvc.bat" 64 || exit /b 1
set HERE=%~dp0
set W=%LPDLC_WORK%
if "%W%"=="" set W=%HERE%..\..\..\work
set SRC=%W%\tools\g722_1\src
set OBJ=%TEMP%\nlpp_g7221_enc_obj
if not exist "%OBJ%" mkdir "%OBJ%"
cd /d "%OBJ%"
cl /nologo /O2 /LD /W2 /FI"%HERE%prelude.h" /I"%SRC%" /I"%HERE%." /Fe"%HERE%nlpp_g7221_enc.dll" "%HERE%nlpp_g7221_enc.c" "%SRC%\basop32.c" "%SRC%\bitstream.c" "%SRC%\sam2coef.c" "%SRC%\common.c" "%SRC%\dct4_a.c" "%SRC%\encoder.c" "%SRC%\huff_tab.c" "%SRC%\tables.c" "%SRC%\utilities.c"
