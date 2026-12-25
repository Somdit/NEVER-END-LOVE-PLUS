@rem NEVER END LOVE PLUS
@rem Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
@rem The terms of use are in LICENSE.md.
@rem DO NOT REMOVE THIS COPYRIGHT NOTICE
@echo off
rem libogg + libvorbis (+ vorbisenc, vorbisfile) from Xiph's sources as one
rem DLL, tools\vorbis\bin\libvorbis.dll (committed), for tools\every\client\every_audio.py (FSB5 Vorbis -> Ogg)
rem and tools\nlpp\sound\voice_pack.py (Ogg -> PCM).
rem Sources: %LPDLC_WORK%\tools\libogg-1.3.5, %LPDLC_WORK%\tools\libvorbis-1.3.7 (official
rem release tarballs, tools\build\fetch_tools.py libogg libvorbis; LPDLC_WORK defaults to work\).
call "%~dp0..\build\msvc.bat" 64 || exit /b 1
cd /d %~dp0\..\..
set W=%LPDLC_WORK%
if "%W%"=="" set W=work
set OGG=%W%\tools\libogg-1.3.5
set VOR=%W%\tools\libvorbis-1.3.7
set OUT=%W%\vorbis
if not exist %OUT%\obj mkdir %OUT%\obj
copy /y tools\vorbis\config_types.h %OGG%\include\ogg\config_types.h >nul
set INC=/I%OGG%\include /I%VOR%\include /I%VOR%\lib
set LIBSRC=analysis bitrate block codebook envelope floor0 floor1 info lookup lpc lsp mapping0 mdct psy registry res0 sharedbook smallft synthesis vorbisenc vorbisfile window
cl /nologo /c /O2 /MD /w %INC% /Fo%OUT%\obj\ %OGG%\src\bitwise.c %OGG%\src\framing.c || exit /b 1
for %%f in (%LIBSRC%) do (
  cl /nologo /c /O2 /MD /w %INC% /Fo%OUT%\obj\ %VOR%\lib\%%f.c || exit /b 1
)
rem export every public ogg_/vorbis_/ov_ function
python tools\vorbis\mkdef.py %OUT%\obj > %OUT%\vorbis.def || exit /b 1
link /nologo /DLL /OUT:%OUT%\libvorbis.dll /DEF:%OUT%\vorbis.def %OUT%\obj\*.obj || exit /b 1
rem the committed copies the tools load (tools\vorbis\bin): fsb5 asks for libvorbis, libvorbisenc and libogg
for %%n in (libvorbis libvorbisenc libogg) do copy /y %OUT%\libvorbis.dll tools\vorbis\bin\%%n.dll >nul
echo built %OUT%\libvorbis.dll, copied to tools\vorbis\bin
