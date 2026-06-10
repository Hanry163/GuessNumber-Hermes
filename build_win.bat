"""
build_win.bat - 构建 Windows exe 版本
运行本脚本前需要安装：pip install kivy pyinstaller
"""
@echo off
chcp 65001 >nul
echo ===== 猜数字游戏 Windows 构建 =====
echo.

:: 设置工作目录为脚本所在目录
cd /d "%~dp0"

:: 检查依赖
echo [*] 检查依赖...
python -c "import kivy" 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [!] 缺少 kivy，正在安装...
    pip install kivy -i https://pypi.tuna.tsinghua.edu.cn/simple
)

pyinstaller --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [!] 缺少 pyinstaller，正在安装...
    pip install pyinstaller
)

:: 清理旧的构建
echo [*] 清理旧的构建文件...
if exist "dist\GuessNumber" rmdir /s /q "dist\GuessNumber"
if exist "build" rmdir /s /q "build"

:: 编译
echo [*] 开始编译 Windows exe...
pyinstaller --onefile --windowed --name "GuessNumber" ^
    --add-data "game_core.py;." ^
    --add-data "network_discovery.py;." ^
    --hidden-import "game_core" ^
    --hidden-import "network_discovery" ^
    main.py

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ===== 构建成功！=====
    echo 输出文件: dist\GuessNumber.exe
    echo.
    echo 注意：由于 Kivy 依赖 SDL2、ANGLE、GLEW 等原生库，
    echo 单文件版可能无法正常运行。如果出错请使用文件夹模式：
    echo pyinstaller --onedir --windowed --name "GuessNumber" main.py
) else (
    echo.
    echo [!] 构建失败，请检查错误信息。
)

pause
