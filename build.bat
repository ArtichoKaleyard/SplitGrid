@echo off
chcp 65001 >nul
REM SplitGrid Build Script (UV Environment)
echo ====================================
echo SplitGrid Project Build Tool
echo ====================================
echo.

REM Clean old build files
echo [1/4] Cleaning old build files...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
echo Clean completed
echo.

REM Check and install pyinstaller in uv environment
echo [2/4] Checking PyInstaller...
uv run python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo PyInstaller not installed, installing...
    uv add --dev pyinstaller
    if errorlevel 1 (
        echo Failed to install PyInstaller
        pause
        exit /b 1
    )
)
echo PyInstaller ready
echo.

REM Build application using uv
echo [3/4] Building application...
uv run pyinstaller SplitGrid.spec --clean
if errorlevel 1 (
    echo Build failed! Check error messages above
    pause
    exit /b 1
)
echo Build completed
echo.

REM Show results
echo [4/4] Build successful!
echo Executable location: dist\SplitGrid.exe
echo.
echo ====================================
echo Build Complete!
echo ====================================
pause
