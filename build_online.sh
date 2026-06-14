#!/bin/bash
# ============================================================
# 猜数字 APK 在线构建脚本 (WSL Ubuntu - 有网络版)
# ============================================================
set -e

echo "===== 猜数字 APK 在线构建 ====="
echo ""

# 1. 设置环境（不包含离线 PIP 设置）
export PERL5LIB="/home/hanry/.local/usr/share/autoconf:/home/hanry/.local/usr/share/automake-1.16"
export AUTOMAKE_LIBDIR="/home/hanry/.local/usr/share/automake-1.16"
export M4="/home/hanry/.local/bin/m4"
export AUTOCONF="/home/hanry/.local/usr/bin/autoconf"
export AUTOHEADER="/home/hanry/.local/usr/bin/autoheader"
export AUTOM4TE="/home/hanry/.local/usr/bin/autom4te"
export AC_MACRODIR="/home/hanry/.local/usr/share/autoconf"
export autom4te_perllibdir="/home/hanry/.local/usr/share/autoconf"
export _lt_pkgdatadir="/home/hanry/.local/share/libtool"
# 不用离线模式，用在线模式
unset PIP_FIND_LINKS
unset PIP_NO_INDEX
export PATH="/home/hanry/.local/bin:/home/hanry/.local/usr/bin:/home/hanry/buildenv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
export LD_LIBRARY_PATH="/home/hanry/.local/share/python-for-android/build/other_builds/hostpython3/desktop/hostpython3/native-build/root/usr/local/lib"

# 2. 激活虚拟环境
source "$HOME/buildenv/bin/activate"
echo "[OK] 虚拟环境已激活"

# 3. 进入项目目录
cd /home/hanry/guessnumber
echo "[OK] 工作目录: $(pwd)"

# 4. 修复 autoreconf 包装器
AUTORECONF_WRAPPER="/home/hanry/.local/bin/autoreconf"
cat > "$AUTORECONF_WRAPPER" << 'WREOF'
#!/bin/bash
export PERL5LIB="/home/hanry/.local/usr/share/autoconf:/home/hanry/.local/usr/share/automake-1.16"
export AUTOMAKE_LIBDIR="/home/hanry/.local/usr/share/automake-1.16"
export M4="/home/hanry/.local/bin/m4"
export AUTOCONF="/home/hanry/.local/usr/bin/autoconf"
export AUTOHEADER="/home/hanry/.local/usr/bin/autoheader"
export AUTOM4TE="/home/hanry/.local/usr/bin/autom4te"
export AC_MACRODIR="/home/hanry/.local/usr/share/autoconf"
export autom4te_perllibdir="/home/hanry/.local/usr/share/autoconf"
export _lt_pkgdatadir="/home/hanry/.local/share/libtool"
unset PIP_FIND_LINKS
unset PIP_NO_INDEX
exec /usr/bin/perl /home/hanry/.local/usr/bin/autoreconf "$@"
WREOF
chmod +x "$AUTORECONF_WRAPPER"
echo "[OK] autoreconf 已修复"

# 5. 打 libffi 补丁
python3 /home/hanry/guessnumber/patch_libffi.py 2>/dev/null || true

# 6. 检查 SDK/NDK
SDK_DIR="/home/hanry/.buildozer/android/platform/android-sdk"
NDK_DIR="/home/hanry/.buildozer/android/platform/android-ndk-r28c"
echo "[OK] Android SDK + NDK 已就绪"

# 7. 检查 hostpython3 包装器
HOSTPY="/home/hanry/.local/share/python-for-android/build/other_builds/hostpython3/desktop/hostpython3/native-build/root/usr/local/bin/python"
if [ ! -f "${HOSTPY}.real" ]; then
    [ -f "$HOSTPY" ] && mv "$HOSTPY" "${HOSTPY}.real" 2>/dev/null
    cat > "$HOSTPY" << 'PYEOF'
#!/bin/bash
export LD_LIBRARY_PATH="/home/hanry/.local/share/python-for-android/build/other_builds/hostpython3/desktop/hostpython3/native-build/root/usr/local/lib:${LD_LIBRARY_PATH}"
exec "/home/hanry/.local/share/python-for-android/build/other_builds/hostpython3/desktop/hostpython3/native-build/root/usr/local/bin/python.real" "$@"
PYEOF
    chmod +x "$HOSTPY"
fi
echo "[OK] hostpython3 包装器就绪"

# 8. 清理旧的 dist（避免冲突）
echo "[INFO] 清理旧 dist..."
rm -rf /home/hanry/.local/share/python-for-android/dists/guessnumber 2>/dev/null || true

# 9. 构建 APK（输出到日志文件）
echo ""
echo "===== 开始构建 APK（在线模式）====="
echo ""

python3 -m pythonforandroid.toolchain apk \
    --sdk-dir "$SDK_DIR" \
    --ndk-dir "$NDK_DIR" \
    --android-api 34 \
    --ndk-api 21 \
    --arch arm64-v8a \
    --bootstrap sdl2 \
    --requirements python3,kivy==2.3.1,pyjnius,android,sdl2_ttf \
    --private . \
    --package org.openclaw.guessnumber \
    --name "猜数字" \
    --version 0.1 \
    --permission INTERNET \
    --permission ACCESS_NETWORK_STATE \
    --permission ACCESS_WIFI_STATE \
    --permission CHANGE_WIFI_MULTICAST_STATE \
    --orientation portrait \
    --dist-name guessnumber \
    --debug 2>&1 | tee /tmp/build_output.log

BUILD_EXIT=${PIPESTATUS[0]}

# 10. 查找并复制 APK
echo ""
echo "===== 查找 APK ====="
APK_FILE=$(find /home/hanry/.local/share/python-for-android/dists/guessnumber -name "*.apk" 2>/dev/null | head -1)
if [ -n "$APK_FILE" ]; then
    echo "[OK] APK 位置: $APK_FILE"
    cp "$APK_FILE" /mnt/c/Users/hanry/Desktop/
    echo "[OK] APK 已复制到桌面"
    ls -lh "$APK_FILE"
else
    echo "[FAIL] APK 未找到，检查构建日志"
    echo "构建退出码: $BUILD_EXIT"
fi
