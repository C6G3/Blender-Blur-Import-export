"""Makes the zip that Blender installs: dist/blur_model_tools-<version>.zip.

    python tools/pack.py

What stays out of it is in blender_manifest.toml, as for Blender's own `extension build`.
"""

import fnmatch
import os
import tomllib
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def is_left_out(path, patterns):
    """Whether a file (its path in the repository, with /) matches one of the patterns, which are like those of .gitignore."""
    folders = path.split("/")
    for pattern in patterns:
        plain = pattern.strip("/")
        if pattern.endswith("/"):
            if folders[0] == plain and len(folders) > 1 or not pattern.startswith("/") and plain in folders[:-1]:
                return True
        elif fnmatch.fnmatch(folders[-1], plain):
            return True
    return False


def main():
    with open(os.path.join(REPO, "blender_manifest.toml"), "rb") as fh:
        manifest = tomllib.load(fh)
    patterns = manifest["build"]["paths_exclude_pattern"]
    files = []
    for folder, _, names in os.walk(REPO):
        for name in names:
            path = os.path.relpath(os.path.join(folder, name), REPO).replace(os.sep, "/")
            if not is_left_out(path, patterns):
                files.append(path)
    os.makedirs(os.path.join(REPO, "dist"), exist_ok=True)
    target = os.path.join(REPO, "dist", f"{manifest['id']}-{manifest['version']}.zip")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(files):
            archive.write(os.path.join(REPO, path), path)
    print(f"{target}: {len(files)} files, {os.path.getsize(target):,} bytes")


if __name__ == "__main__":
    main()
