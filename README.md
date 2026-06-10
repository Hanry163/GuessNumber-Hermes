# 🎯 猜数字游戏

## 游戏规则

- 服务器随机生成 **4 位不重复数字**（0-9 中选 4 个不同的数字）
- 玩家每次猜 **4 位数字**（数字可以重复）
- 反馈结果显示 **两个数字**：
  - **左边数字**：数字正确的个数（猜中的数字在秘密数字中出现的次数）
  - **右边数字**：位置也正确的个数
- 全部猜对（4 数字正确 + 4 位置正确）→ **SURPRISE!** 🎉

## 模式

### 🎮 单机模式
在本机独立进行游戏。

### 🌐 联网模式
局域网内多人对战，最多 **4 台设备**（含服务器）。

**流程：**
1. 一台设备开启「作为服务器」→ 显示本机 IP
2. 其他设备「搜索并加入」或手动输入服务器 IP
3. 服务器确认参与者后点击「开始游戏」
4. 任意参与者猜中后游戏结束，服务器公布胜者
5. 服务器选择「开始新游戏」或「退出」
6. 服务器可「移交」给其他设备

## 项目结构

```
guess-number-game/
├── main.py                # Kivy GUI 主程序
├── game_core.py           # 游戏核心逻辑
├── network_discovery.py   # 局域网发现与通信
├── build_win.bat          # Windows 构建脚本
├── buildozer.spec         # Android 构建配置
├── dist/                  # 编译输出
│   └── GuessNumber/       # Windows exe
└── bin/                   # Android APK (需在Linux/Mac下构建)
```

## Windows 版本

### 构建方式

```bash
# 方法1：运行构建脚本
build_win.bat

# 方法2：手动运行 PyInstaller
pip install kivy pyinstaller
pyinstaller --onedir --windowed --name "GuessNumber" ^
    --add-data "game_core.py;." ^
    --add-data "network_discovery.py;." ^
    --hidden-import "game_core" ^
    --hidden-import "network_discovery" main.py
```

### 运行

直接运行 `dist/GuessNumber/GuessNumber.exe`

## Android 版本

### 构建方式（需在 Linux/macOS 上）

```bash
# 安装 buildozer
pip install buildozer

# 构建 APK
cd guess-number-game
buildozer android debug

# APK 在 bin/ 目录下
```

或者在 WSL2 / Docker 中构建。

### 直接运行

```bash
# 如果安装了 Kivy 可直接运行
python main.py
```

## 网络说明

- **UDP 广播发现**：端口 45678
- **TCP 游戏通信**：端口 45679
- 需要同一局域网段
- 防火墙需允许这两个端口的通信

## 技术栈

- **Python 3.12+** + **Kivy 2.3.1** 跨平台 GUI
- **PyInstaller** 打包 Windows exe
- **Buildozer** 打包 Android APK
- 原生 **socket** 实现局域网通信
