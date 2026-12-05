@echo off
rem Builds dist\PokemonStadiumAccess-<version>.zip, the ready-to-use download.
setlocal
cd /d "%~dp0"

python -m pip install -q -r requirements.txt pyinstaller || exit /b 1
for /f %%v in ('python -c "import main; print(main.__version__)"') do set VERSION=%%v

python -m PyInstaller --noconfirm --clean --console --log-level WARN ^
  --name PokemonStadiumAccess ^
  --collect-all accessible_output2 ^
  --add-data "keys.json;." --add-data "messages.json;." ^
  --hidden-import win32com.client ^
  main.py || exit /b 1

copy /y README.md dist\PokemonStadiumAccess\README.txt >nul
copy /y LICENSE dist\PokemonStadiumAccess\LICENSE.txt >nul
copy /y CHANGELOG.md dist\PokemonStadiumAccess\CHANGELOG.txt >nul
rem The copies next to the exe are the ones the player edits.
copy /y keys.json dist\PokemonStadiumAccess\ >nul
copy /y messages.json dist\PokemonStadiumAccess\ >nul

set ZIP=dist\PokemonStadiumAccess-%VERSION%.zip
if exist "%ZIP%" del "%ZIP%"
powershell -NoProfile -Command "Compress-Archive -Path dist\PokemonStadiumAccess -DestinationPath '%ZIP%'" || exit /b 1
echo Built %ZIP%
