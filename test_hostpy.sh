#!/bin/bash
# Test hostpython3 wrapper
HOSTPY="/home/hanry/.local/share/python-for-android/build/other_builds/hostpython3/desktop/hostpython3/native-build/root/usr/local/bin/python"
echo "Wrapper file:"
ls -la "$HOSTPY"
echo "---"
echo "Real file:"
ls -la "$HOSTPY.real"
echo "---"
echo "Running hostpython3:"
"$HOSTPY" --version 2>&1
echo "Exit code: $?"
