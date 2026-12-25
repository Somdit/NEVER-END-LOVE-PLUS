@echo off
rem For PCs on which the build stops by itself: the math library uses its basic code, which works on every processor.
cd /d "%~dp0"
set OPENBLAS_CORETYPE=Prescott
call "%~dp0builder.bat"
