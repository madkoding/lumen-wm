import os, shutil, struct, subprocess, tempfile, unittest
from unittest import mock

from gi.repository import Gio, GLib

import lumen_files_apps as apps


class Names(unittest.TestCase):
    def test_only_the_applications_name(self):
        for filename, name in (("ALCOM.AppImage", "ALCOM"), ("Obsidian-1.5.3-x86_64.AppImage", "Obsidian"),
                               ("krita_5.2.0_amd64.deb", "krita"), ("My Tool v2.1 linux.AppImage", "My Tool"),
                               ("Blender-x86_64.AppImage", "Blender"), ("org.gimp.GIMP.desktop", "org.gimp.GIMP"),
                               ("7zip.AppImage", "7zip"), (".deb", ".deb")):
            self.assertEqual(apps.app_name(filename), name, filename)


def appimage(filesystem=None, fuse=False, kind=b"AI\x02"):
    """The bytes of an AppImage: an ELF runtime that ends at 128, and a SquashFS (a bare superblock if none)."""
    head = bytearray(64)
    head[:4], head[4], head[5], head[6] = b"\x7fELF", 2, 1, 1
    head[8:11] = kind
    struct.pack_into("<Q", head, 0x28, 64)
    struct.pack_into("<HH", head, 0x3A, 64, 1)
    body = bytearray(64)
    if fuse:
        body[8:20] = b"libfuse.so.2"
    if filesystem is None:
        filesystem = bytearray(96)
        filesystem[:4] = b"hsqs"
        struct.pack_into("<Q", filesystem, 40, 96)
    return bytes(head + body) + bytes(filesystem)


class Installing(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        h = self.home.name
        for patch in (mock.patch.object(GLib, "get_home_dir", return_value=h),
                      mock.patch.object(GLib, "get_user_data_dir", return_value=h + "/data")):
            patch.start()
            self.addCleanup(patch.stop)

    def file(self, name, data=None):
        data = appimage() if data is None else data
        path = os.path.join(self.home.name, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_an_appimage_moves_in_runs_and_joins_the_start_menu(self):
        source = self.file('My "App" $1-2.0.AppImage')
        uri = apps.install_appimage(source)
        dest = Gio.File.new_for_uri(uri).get_path()
        self.assertEqual(os.path.dirname(dest), self.home.name + "/Applications")
        self.assertFalse(os.path.exists(source))
        self.assertTrue(os.access(dest, os.X_OK))
        self.assertEqual(apps.launchable(dest), "program")
        entry, = os.listdir(self.home.name + "/data/applications")
        key = GLib.KeyFile()
        key.load_from_file(self.home.name + "/data/applications/" + entry, GLib.KeyFileFlags.NONE)
        ok, argv = GLib.shell_parse_argv(key.get_string("Desktop Entry", "Exec").replace("%%", "%"))
        self.assertEqual(argv, [dest])

    def test_it_does_not_write_over_one_already_there(self):
        old, new = appimage() + b"old", appimage() + b"new"
        apps.install_appimage(self.file("A.AppImage", old))
        with self.assertRaises(FileExistsError):
            apps.install_appimage(self.file("A.AppImage", new))
        with open(self.home.name + "/Applications/A.AppImage", "rb") as f:
            self.assertEqual(f.read(), old)

    def test_what_can_be_installed(self):
        for fam, name, kind in (("debian", "a.deb", "package"), ("debian", "b.APPIMAGE", "appimage"),
                                ("debian", "c.txt", None), ("debian", "d.rpm", None), ("fedora", "d.rpm", "package"),
                                ("arch", "e-1-1-x86_64.pkg.tar.zst", "package"), ("arch", "a.deb", None),
                                ("arch", "PKGBUILD", "aur"), ("debian", "PKGBUILD", None)):
            self.assertEqual(apps.kind(Gio.File.new_for_path(self.file(name, b"x")).get_uri(), fam), kind,
                             (fam, name))
        self.assertIsNone(apps.kind("http://example.org/a.deb", "debian"))
        with self.assertRaises(OSError):
            apps.package_info(self.file("bad.deb", b"x"), "debian")

    @unittest.skipUnless(shutil.which("dpkg-deb"), "no dpkg-deb")
    def test_a_packages_name_and_version(self):
        root = os.path.join(self.home.name, "pkg", "DEBIAN")
        os.makedirs(root)
        with open(root + "/control", "w") as f:
            f.write("Package: lumen-probe\nVersion: 1.2\nArchitecture: all\nMaintainer: x\nDescription: A probe\n")
        subprocess.run(["dpkg-deb", "--root-owner-group", "-b", os.path.dirname(root), self.home.name + "/p.deb"],
                       check=True, capture_output=True)
        self.assertEqual(apps.package_info(self.home.name + "/p.deb", "debian"),
                         {"Package": "lumen-probe", "Version": "1.2", "Description": "A probe", "More": ""})

    def test_a_link_to_an_installed_application_runs_even_if_that_links_on(self):
        apps_dir = self.home.name + "/Applications"
        os.makedirs(apps_dir)
        real = self.file("real.desktop", b"[Desktop Entry]\nType=Application\nName=Real\nExec=true\n")
        os.symlink(real, apps_dir + "/a.desktop")      # outside the system's folders
        self.assertIsNone(apps.launchable(apps_dir + "/a.desktop"))
        with mock.patch("os.readlink", return_value="/usr/share/applications/x.desktop"):
            self.assertEqual(apps.launchable(apps_dir + "/a.desktop"), "desktop")
        plain = apps_dir + "/b.desktop"
        with open(plain, "w") as f:
            f.write("[Desktop Entry]\n")
        self.assertIsNone(apps.launchable(plain))
        os.chmod(plain, 0o755)
        self.assertEqual(apps.launchable(plain), "desktop")

    def test_which_package_an_application_belongs_to(self):
        link = self.home.name + "/d.desktop"
        os.symlink("/usr/bin/true", link)
        self.assertIsNotNone(apps.package_of(link))          # coreutils
        os.symlink("/nonexistent/x.desktop", self.home.name + "/e.desktop")
        self.assertIsNone(apps.package_of(self.home.name + "/e.desktop"))
        self.assertIsNone(apps.package_of(self.file("plain.desktop", b"x")))
        self.assertEqual(apps.remove_command("x", have=lambda n: "/" + n, fam="debian")[:3],
                         ["pkexec", "env", "DEBIAN_FRONTEND=noninteractive"])
        self.assertEqual(apps.remove_command("x", have=lambda n: "/" + n, fam="arch"),
                         ["pkexec", "pacman", "-R", "--noconfirm", "x"])

    def test_an_appimage_leaves_the_start_menu_when_forgotten(self):
        dest = Gio.File.new_for_uri(apps.install_appimage(self.file("Z-1.0.AppImage"))).get_path()
        entries = self.home.name + "/data/applications"
        self.assertEqual(len(os.listdir(entries)), 1)
        apps.forget_appimage(dest)
        self.assertEqual(os.listdir(entries), [])

    def test_only_a_whole_appimage_is_one(self):
        whole = appimage()
        cut = bytearray(whole)
        struct.pack_into("<Q", cut, 128 + 40, 1 << 20)          # its filesystem says it goes on for a MiB
        for data, reason in ((b"", "empty"), (b"<!DOCTYPE html><html>", "not-program"), (whole[:100], "incomplete"),
                             (bytes(cut), "incomplete"), (whole, None), (whole + b"more", None),
                             (whole[:8] + bytes(3) + whole[11:128] + bytes(96), "not-program"),   # a plain ELF
                             (appimage(kind=b"AI\x01")[:128], None)):     # type 1: ISO 9660, not looked into
            self.assertEqual(apps.check_appimage(self.file("c.AppImage", data)), reason, (data[:12], reason))

    def test_an_empty_download_is_not_installed(self):
        source = self.file("Bambu.AppImage", b"")
        with self.assertRaises(apps.BadAppImage) as caught:
            apps.install_appimage(source)
        self.assertEqual(caught.exception.reason, "empty")
        self.assertTrue(os.path.exists(source))
        self.assertFalse(os.path.exists(self.home.name + "/Applications/Bambu.AppImage"))
        self.assertFalse(os.path.exists(self.home.name + "/data/applications"))

    def test_without_fuse_2_one_that_needs_it_runs_extracted(self):
        old, new = self.file("old.AppImage", appimage(fuse=True)), self.file("new.AppImage")
        self.assertEqual(apps.run_argv(old, fuse2=False), ["env", "APPIMAGE_EXTRACT_AND_RUN=1", old])
        self.assertEqual(apps.run_argv(old, fuse2=True), [old])
        self.assertEqual(apps.run_argv(new, fuse2=False), [new])
        dest = Gio.File.new_for_uri(apps.install_appimage(old)).get_path()
        with mock.patch.object(apps, "_has_fuse2", return_value=False):
            apps.forget_appimage(dest)
            apps.add_to_menu(dest)
        entry, = os.listdir(self.home.name + "/data/applications")
        key = GLib.KeyFile()
        key.load_from_file(self.home.name + "/data/applications/" + entry, GLib.KeyFileFlags.NONE)
        self.assertEqual(GLib.shell_parse_argv(key.get_string("Desktop Entry", "Exec"))[1],
                         ["env", "APPIMAGE_EXTRACT_AND_RUN=1", dest])

    def squashfs(self, files):
        root = tempfile.mkdtemp(dir=self.home.name)
        for name, data in files.items():
            if isinstance(data, tuple):
                os.symlink(data[0], os.path.join(root, name))
            else:
                with open(os.path.join(root, name), "wb") as f:
                    f.write(data)
        image = self.home.name + "/fs.img"
        subprocess.run(["mksquashfs", root, image, "-noappend", "-all-root", "-quiet", "-no-progress"], check=True,
                       capture_output=True)
        with open(image, "rb") as f:
            return f.read()

    @unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("unsquashfs"), "no squashfs-tools")
    def test_the_start_menu_has_its_own_name_icon_and_files(self):
        png = b"\x89PNG\r\n\x1a\n" + b"probe" * 10
        fs = self.squashfs({"probe.desktop": "[Desktop Entry]\nType=Application\nName=Probe Studio\n"
                            "Name[es]=Sonda\nComment=Probes\nCategories=Graphics;\nExec=AppRun --x %U\n"
                            "Icon=probe\nMimeType=model/stl;\nX-AppImage-Version=1\n".encode(),
                            "probe.png": png, ".DirIcon": ("probe.png",), "AppRun": b"#!/bin/sh\n"})
        dest = Gio.File.new_for_uri(apps.install_appimage(self.file("Probe_Studio-2.0-x86_64.AppImage",
                                                                    appimage(fs)))).get_path()
        entry, = os.listdir(self.home.name + "/data/applications")
        key = GLib.KeyFile()
        key.load_from_file(self.home.name + "/data/applications/" + entry, GLib.KeyFileFlags.KEEP_TRANSLATIONS)
        g = "Desktop Entry"
        self.assertEqual(key.get_string(g, "Name"), "Probe Studio")
        self.assertEqual(key.get_value(g, "Name[es]"), "Sonda")
        self.assertEqual(key.get_string(g, "MimeType"), "model/stl;")
        self.assertEqual(GLib.shell_parse_argv(key.get_string(g, "Exec"))[1], [dest, "%U"])
        self.assertNotIn("X-AppImage-Version", key.get_keys(g)[0])
        icon = key.get_string(g, "Icon")
        with open(icon, "rb") as f:
            self.assertEqual(f.read(), png)
        self.assertTrue(icon.endswith(".png"))
        apps.forget_appimage(dest)
        self.assertFalse(os.path.exists(icon))
        self.assertEqual(os.listdir(self.home.name + "/data/applications"), [])

    @unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("unsquashfs"), "no squashfs-tools")
    def test_an_icon_out_of_the_appimage_is_not_read(self):
        fs = self.squashfs({".DirIcon": ("/etc/hostname",), "x.desktop": b"[Desktop Entry]\nName=X\n"})
        dest = Gio.File.new_for_uri(apps.install_appimage(self.file("X.AppImage", appimage(fs)))).get_path()
        meta = apps.appimage_meta(dest)
        self.assertIsNone(meta["icon"])
        self.assertEqual(meta["entry"].get_string("Desktop Entry", "Name"), "X")

    @unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("unsquashfs"), "no squashfs-tools")
    def test_the_applications_folder_shows_it_as_the_start_menu_does(self):
        png = b"\x89PNG\r\n\x1a\n" + b"icon" * 10
        fs = self.squashfs({"p.desktop": b"[Desktop Entry]\nName=Probe Studio\nIcon=p\n", "p.png": png})
        dest = Gio.File.new_for_uri(apps.install_appimage(self.file("probe-1.0.AppImage", appimage(fs)))).get_path()
        name, icon = apps.shown(dest, False)
        self.assertEqual(name, "Probe Studio")
        with open(Gio.Icon.new_for_string(icon).get_file().get_path(), "rb") as f:
            self.assertEqual(f.read(), png)
        self.assertTrue(apps.menu_entry(dest).endswith("/lumen-appimage-probe.desktop"))
        apps.forget_appimage(dest)
        self.assertEqual(apps.shown(dest, False), ("probe", None))
        self.assertIsNone(apps.menu_entry(dest))

    def test_appimages_copied_in_by_hand_join_the_start_menu(self):
        folder = self.home.name + "/Applications"
        os.makedirs(folder)
        for name, data, mode in (("Good.AppImage", appimage(), 0o755), ("Empty.AppImage", b"", 0o755),
                                 ("Still.AppImage", appimage(), 0o644), ("notes.txt", b"x", 0o755)):
            with open(os.path.join(folder, name), "wb") as f:
                f.write(data)
            os.chmod(os.path.join(folder, name), mode)
        made = apps.adopt_appimages()
        self.assertEqual([os.path.basename(m) for m in made], ["lumen-appimage-Good.desktop"])
        self.assertEqual(apps.adopt_appimages(), [])                # once
        apps.install_appimage(self.file("Good-2.0.AppImage"))      # another of the same name
        self.assertEqual(sorted(os.listdir(self.home.name + "/data/applications")),
                         ["lumen-appimage-Good-2.desktop", "lumen-appimage-Good.desktop"])

    @unittest.skipUnless(shutil.which("dpkg-deb"), "no dpkg-deb")
    def test_a_description_in_utf8_reads_whatever_the_locale(self):
        root = os.path.join(self.home.name, "u", "DEBIAN")
        os.makedirs(root)
        with open(root + "/control", "w", encoding="utf-8") as f:
            f.write("Package: nandu-prueba\nVersion: 2.0\nArchitecture: all\nMaintainer: José <j@x>\n"
                    "Description: Reproductor de vídeo — 日本語 ñ\n Segunda línea con acentos: áéíóú ¿qué?\n .\n"
                    " Y un párrafo más.\n")
        subprocess.run(["dpkg-deb", "--root-owner-group", "-b", os.path.dirname(root), self.home.name + "/u.deb"],
                       check=True, capture_output=True, env=dict(os.environ, LC_ALL="C"))
        with mock.patch.dict(os.environ, {"LC_ALL": "C", "LANG": "C"}):
            info = apps.package_info(self.home.name + "/u.deb", "debian")
        self.assertEqual(info["Description"], "Reproductor de vídeo — 日本語 ñ")
        self.assertEqual(info["More"], "Segunda línea con acentos: áéíóú ¿qué?\n\nY un párrafo más.")

    def test_how_a_package_is_installed(self):
        with_pkexec = apps.install_command("/x/a.deb", have=lambda n: "/usr/bin/" + n, fam="debian")
        self.assertEqual(with_pkexec[0], "pkexec")
        with_sudo = apps.install_command("/x/a.deb", have=lambda n: n == "sudo" or None, silent_sudo=True,
                                         fam="debian")
        self.assertEqual(with_sudo[:2], ["sudo", "-n"])
        asking = apps.install_command("/x/a.deb", have=lambda n: "/usr/bin/x-terminal-emulator"
                                      if n == "x-terminal-emulator" else None, silent_sudo=False, fam="debian")
        self.assertEqual(asking[:2], ["/usr/bin/x-terminal-emulator", "-e"])
        for argv in (with_pkexec, with_sudo, asking):
            self.assertEqual(argv[-2:], ["--no-remove", "/x/a.deb"])
        self.assertEqual(apps.install_command("/x/a.rpm", have=lambda n: "/usr/bin/" + n, fam="fedora"),
                         ["pkexec", "dnf", "install", "-y", "--setopt=install_weak_deps=False", "/x/a.rpm"])
        chosen = apps.install_command("/x/a.deb", have=lambda n: "/usr/bin/" + n, fam="debian", optional=["r"],
                                      remove=True)
        self.assertEqual(chosen[-2:], ["/x/a.deb", "r"])
        self.assertNotIn("--no-remove", chosen)

    def test_a_terminal_where_there_is_no_x_terminal_emulator(self):
        # xterm, at least, by its program when it has no desktop file
        program, flag = apps.terminal(have=lambda n: "/usr/bin/xterm" if n == "xterm" else None)
        self.assertEqual((program, flag), ("/usr/bin/xterm", "-e"))
        self.assertEqual(apps.terminal(have=lambda n: None), (None, None))


if __name__ == "__main__":
    unittest.main()
