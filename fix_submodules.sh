#!/bin/bash
THIRD_DIR="/home/hanry/.local/share/python-for-android/build/bootstrap_builds/sdl2/jni/SDL2_image/external/libjxl/third_party"
for d in lodepng lcms googletest sjpeg skcms brotli highway; do
    if [ -d "$THIRD_DIR/$d" ]; then
        touch "$THIRD_DIR/$d/placeholder.txt"
    else
        mkdir -p "$THIRD_DIR/$d"
        touch "$THIRD_DIR/$d/placeholder.txt"
    fi
    echo "Created placeholder in $d"
done
