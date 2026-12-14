@echo off
chcp 65001 >nul
setlocal

echo ============================================
echo  Сборка приложения "Стикеры пациентов" в EXE
echo ============================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo [ОШИБКА] Python не найден.
    echo Установите его с https://python.org ^("Add python.exe to PATH"^) и запустите файл снова.
    pause
    exit /b 1
)

echo Установка PyInstaller...
python -m pip install --upgrade --quiet pyinstaller
if errorlevel 1 (
    echo [ОШИБКА] Не удалось установить PyInstaller.
    pause
    exit /b 1
)

echo Сборка...
python -m PyInstaller --noconfirm --onefile --windowed ^
    --name "PatientStickers" ^
    patient_stickers.py
if errorlevel 1 (
    echo [ОШИБКА] Сборка не удалась.
    pause
    exit /b 1
)

echo.
echo Готово! Файл лежит здесь:  dist\PatientStickers.exe
echo Его можно скопировать на другой компьютер и запускать без Python.
echo.
start "" dist
pause
