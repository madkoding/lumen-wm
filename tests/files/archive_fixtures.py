"""Archives made for the archive tests: real ones, by 7z and tarfile."""
import os, shutil, subprocess, tarfile, tempfile

from gi.repository import Gio

SEVEN = shutil.which("7z") or shutil.which("7zz") or shutil.which("7za")
ZSTD = shutil.which("zstd")


def tree(root, files):
    """files: {relative path: bytes, or ("link", target)}; folders are made as needed."""
    for name, data in files.items():
        path = os.path.join(root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if isinstance(data, tuple):
            os.symlink(data[1], path)
        else:
            with open(path, "wb") as f:
                f.write(data)


def make(dest, files, password=None, hide_names=False):
    """An archive at dest (its format told by its end) holding files; its URI."""
    src = tempfile.mkdtemp()
    try:
        tree(src, files)
        tops = sorted({n.split("/")[0] for n in files})
        lower = dest.lower()
        if lower.endswith((".zip", ".7z")):
            args = [SEVEN, "a", "-snl", "-bd", "-y"]
            if password:
                args.append("-p" + password)
                if lower.endswith(".zip"):
                    args.append("-mem=AES256")
                elif hide_names:
                    args.append("-mhe=on")
            subprocess.run(args + ["--", dest] + tops, cwd=src, check=True, capture_output=True)
        elif lower.endswith(".tar.zst"):
            plain = dest[:-4]
            with tarfile.open(plain, "w") as tf:
                for t in tops:
                    tf.add(os.path.join(src, t), t)
            subprocess.run([ZSTD, "-q", "--rm", "-f", "-o", dest, plain], check=True)
        else:
            mode = {".tar": "w", ".tar.gz": "w:gz", ".tgz": "w:gz", ".tar.xz": "w:xz", ".tar.bz2": "w:bz2"}[
                next(e for e in (".tar.gz", ".tgz", ".tar.xz", ".tar.bz2", ".tar") if lower.endswith(e))]
            with tarfile.open(dest, mode) as tf:
                for t in tops:
                    tf.add(os.path.join(src, t), t)
    finally:
        shutil.rmtree(src)
    return Gio.File.new_for_path(dest).get_uri()
