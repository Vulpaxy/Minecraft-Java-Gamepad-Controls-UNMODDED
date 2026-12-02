@echo off
rem Builds "dist\MC Controller Mapper.exe" (one file, no console window).
rem PyInstaller's scratch files go to %TEMP% so OneDrive syncing can't lock them.
cd /d "%~dp0"
set WORK=%TEMP%\mcmap_build
python -m pip install -r requirements.txt pyinstaller || goto :err
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "MC Controller Mapper" ^
  --workpath "%WORK%" --specpath "%WORK%" --distpath "%~dp0dist" ^
  --icon "%~dp0assets\icon.ico" ^
  --add-data "%~dp0assets\icon.ico;." ^
  --hidden-import pystray._win32 ^
  --exclude-module numpy ^
  "%~dp0MC Controller Mapper.pyw" || goto :err
echo.
echo Built: dist\MC Controller Mapper.exe
goto :eof
:err
echo Build failed.
exit /b 1
