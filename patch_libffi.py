#!/usr/bin/env python3
"""Patch the libffi recipe to skip autoreconf if configure already exists."""
import os

# Path to the libffi recipe
recipe_path = os.path.expanduser(
    "~/buildenv/lib/python3.12/site-packages/pythonforandroid/recipes/libffi/__init__.py"
)

with open(recipe_path, "r") as f:
    src = f.read()

# Make autoreconf conditional: only run if configure doesn't exist
old = """            if not exists('configure'):
                shprint(sh.Command('./autogen.sh'), _env=env)
            shprint(sh.Command('autoreconf'), '-vif', _env=env)"""

new = """            if not exists('configure'):
                shprint(sh.Command('./autogen.sh'), _env=env)
                shprint(sh.Command('autoreconf'), '-vif', _env=env)"""

src = src.replace(old, new)

with open(recipe_path, "w") as f:
    f.write(src)

print("Patched libffi recipe: autoreconf only runs if configure is missing")
