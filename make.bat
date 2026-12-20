@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

rem ======================================================================
rem ZAP Compiler Build System for Windows
rem ======================================================================

rem Configuration
set "APPNAME=p1"
set "LIBDIR=lib"
set "SRC1DIR=src1"
set "SRC2DIR=src2"
set "OBJDIR=obj"
set "BINDIR=out"

rem Compiler and assembler tools
set "PY=python"
python3 -c "" >nul 2>&1
if not errorlevel 1 set "PY=python3"
set "ZC=%PY% compiler.py"
set "AS=ca65"
set "LD=ld65"
set "DA=da65"

rem Paths
set "APPDIR=%APPNAME%"
set "APPSRC1DIR=%APPDIR%\%SRC1DIR%"
set "APPSRC1=%APPSRC1DIR%\%APPNAME%.zap"
set "APPSRC2DIR=%APPDIR%\%SRC2DIR%"
set "APPSRC=%APPSRC2DIR%\%APPNAME%.s"
set "APPOBJDIR=%APPDIR%\%OBJDIR%"
set "APPOBJ=%APPOBJDIR%\%APPNAME%.o"
set "APPBINDIR=%APPDIR%\%BINDIR%"
set "APPBIN=%APPBINDIR%\%APPNAME%"

rem CPU options
set "ATARI_CPU=6502"
set "ATARI_AS_OPTS=-I %LIBDIR% -t none --cpu %ATARI_CPU% -g"
set "SBC_CPU=w65c02"
set "SBC_AS_OPTS=-I %LIBDIR% -t none --cpu %SBC_CPU% -g"
rem Note: -g flag enables debug info generation in object files for VICE/Oricutron debugging


rem ======================================================================
rem Parse command line arguments
rem ======================================================================

if "%1"=="" goto all
if /I "%1"=="all" goto all
if /I "%1"=="atari" goto atari
if /I "%1"=="sbc" goto sbc
if /I "%1"=="run" goto run
if /I "%1"=="tests" goto tests
if /I "%1"=="test" goto tests
if /I "%1"=="clean" goto clean
if /I "%1"=="compile_atari" goto compile_atari
if /I "%1"=="compile_sbc" goto compile_sbc

echo Unknown target: %1
echo.
echo Available targets:
echo   all            - Build Atari binary (default)
echo   atari          - Build Atari binary
echo   sbc            - Build SBC binary
echo   run            - Build and run Atari binary in emulator
echo   tests          - Run full test suite
echo   test [paths]   - Test only some directories under tests/ (e.g., "test pass/015-for-loop")
echo   clean          - Clean build artifacts
goto end


rem ======================================================================
rem Target: all (default - builds atari)
rem ======================================================================
:all
goto atari


rem ======================================================================
rem Target: run (builds atari then runs in emulator)
rem ======================================================================
:run
echo.
echo ==========================================
echo Building and running Atari binary...
echo ==========================================
call :atari
if errorlevel 1 goto error
echo.
echo Running in Atari emulator...
atari800 -basic "%APPBIN%.com"
goto end


rem ======================================================================
rem Target: atari
rem ======================================================================
:atari
call :compile_atari
if errorlevel 1 exit /b 1

echo Assembling Atari executable header...
%AS% %ATARI_AS_OPTS% %LIBDIR%\atari\exehdr.s -o %APPOBJDIR%\exehdr.o
if errorlevel 1 exit /b 1

echo Linking Atari binary...
%LD% -C cfg\my_atari.cfg %APPOBJ% %APPOBJDIR%\exehdr.o -o %APPBIN%.com
if errorlevel 1 exit /b 1

echo Creating cut binary (skipping header)...
%PY% -c "d=open(r'%APPBIN%.com','rb').read();open(r'%APPBIN%.cut','wb').write(d[6:])"
if errorlevel 1 exit /b 1

echo Disassembling binary...
%DA% --cpu %ATARI_CPU% --multi-pass -i cfg/my_atari.info  --comments 3 --hexoffs --verbose --verbose %APPBIN%.cut > %APPBIN%.da65
if errorlevel 1 exit /b 1

echo.
echo ✓ Atari build complete: %APPBIN%.com
exit /b 0


rem ======================================================================
rem Target: compile_atari
rem ======================================================================
:compile_atari
echo Creating directories...
if not exist "%APPSRC2DIR%" mkdir "%APPSRC2DIR%"
if not exist "%APPOBJDIR%" mkdir "%APPOBJDIR%"
if not exist "%APPBINDIR%" mkdir "%APPBINDIR%"

echo Compiling ZAP source to assembly...
%ZC% -6502 %APPSRC1% -o %APPSRC%
if errorlevel 1 exit /b 1

echo Assembling to object file...
%AS% %ATARI_AS_OPTS% %APPSRC% -o %APPOBJ%
if errorlevel 1 exit /b 1

exit /b 0


rem ======================================================================
rem Target: sbc
rem ======================================================================
:sbc
call :compile_sbc
if errorlevel 1 exit /b 1

echo Assembling SBC executable header...
%AS% %SBC_AS_OPTS% %LIBDIR%\atari\exehdr.s -o %APPOBJDIR%\exehdr.o
if errorlevel 1 exit /b 1

echo Linking SBC binary...
%LD% -C cfg\my_sbc.cfg %APPOBJ% -o %APPBIN%.com
if errorlevel 1 exit /b 1

echo Disassembling binary...
%DA% --cpu %SBC_CPU% --multi-pass -i cfg/my_atari.info  --comments 3 --hexoffs --verbose --verbose %APPBIN%.cut > %APPBIN%.da65
if errorlevel 1 exit /b 1

echo.
echo ✓ SBC build complete: %APPBIN%.com
exit /b 0


rem ======================================================================
rem Target: compile_sbc
rem ======================================================================
:compile_sbc
echo Creating directories...
if not exist "%APPSRC2DIR%" mkdir "%APPSRC2DIR%"
if not exist "%APPOBJDIR%" mkdir "%APPOBJDIR%"
if not exist "%APPBINDIR%" mkdir "%APPBINDIR%"

echo Compiling ZAP source to assembly...
%ZC% %APPSRC1% -o %APPSRC%
if errorlevel 1 exit /b 1

echo Assembling to object file...
%AS% %SBC_AS_OPTS% %APPSRC% -o %APPOBJ%
if errorlevel 1 exit /b 1

exit /b 0


rem ======================================================================
rem Target: tests, test (all tests or the given directories, see tests\run_tests.py)
rem ======================================================================
:tests
set "CASES_FAILED="
if not "%~2"=="" goto old_tests
%PY% tests\check_runner.py
if errorlevel 1 set "CASES_FAILED=1"
%PY% tests\run_cases.py
if errorlevel 1 set "CASES_FAILED=1"
:old_tests
%PY% tests\run_tests.py %2 %3 %4 %5 %6 %7 %8 %9
if errorlevel 1 exit /b 1
if defined CASES_FAILED exit /b 1
exit /b 0


rem ======================================================================
rem Target: clean
rem ======================================================================
:clean
echo Cleaning build artifacts...

if exist "%APPOBJDIR%\*.o" del /Q "%APPOBJDIR%\*.o" 2>nul
if exist "%APPBINDIR%\*.com" del /Q "%APPBINDIR%\*.com" 2>nul
if exist "%APPBINDIR%\*.cut" del /Q "%APPBINDIR%\*.cut" 2>nul
if exist "%APPBINDIR%\*.da65" del /Q "%APPBINDIR%\*.da65" 2>nul
if exist "%APPSRC2DIR%\*.s" del /Q "%APPSRC2DIR%\*.s" 2>nul
if exist "%APPSRC2DIR%\*.inc" del /Q "%APPSRC2DIR%\*.inc" 2>nul

rem Clean test artifacts recursively in subdirectories
for /R "tests\pass" %%f in (*.s) do del /Q "%%f" 2>nul
for /R "tests\pass" %%f in (*.o) do del /Q "%%f" 2>nul
for /R "tests\pass" %%f in (*.com) do del /Q "%%f" 2>nul
for /R "tests\pass" %%f in (*.txt) do del /Q "%%f" 2>nul
for /R "tests\pass" %%f in (*.cut) do del /Q "%%f" 2>nul
for /R "tests\pass" %%f in (*.da65) do del /Q "%%f" 2>nul
for /R "tests\fail" %%f in (*.s) do del /Q "%%f" 2>nul
for /R "tests\fail" %%f in (*.o) do del /Q "%%f" 2>nul
for /R "tests\fail" %%f in (*_actual.err) do del /Q "%%f" 2>nul

echo Clean complete
goto end


rem ======================================================================
rem Error handler
rem ======================================================================
:error
echo.
echo Build failed!
exit /b 1


rem ======================================================================
rem End
rem ======================================================================
:end
endlocal
