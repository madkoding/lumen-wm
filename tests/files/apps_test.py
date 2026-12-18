import os, shutil, subprocess, tempfile, unittest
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


class Installing(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        h = self.home.name
        for patch in (mock.patch.object(GLib, "get_home_dir", return_value=h),
                      mock.patch.object(GLib, "get_user_data_dir", return_value=h + "/data")):
            patch.start()
            self.addCleanup(patch.stop)

    def file(self, name, data=b"x"):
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
        apps.install_appimage(self.file("A.AppImage", b"old"))
        with self.assertRaises(FileExistsError):
            apps.install_appimage(self.file("A.AppImage", b"new"))
        with open(self.home.name + "/Applications/A.AppImage", "rb") as f:
            self.assertEqual(f.read(), b"old")

    def test_what_can_be_installed(self):
        for fam, name, kind in (("debian", "a.deb", "package"), ("debian", "b.APPIMAGE", "appimage"),
                                ("debian", "c.txt", None), ("debian", "d.rpm", None), ("fedora", "d.rpm", "package"),
                                ("arch", "e-1-1-x86_64.pkg.tar.zst", "package"), ("arch", "a.deb", None),
                                ("arch", "PKGBUILD", "aur"), ("debian", "PKGBUILD", None)):
            self.assertEqual(apps.kind(Gio.File.new_for_path(self.file(name)).get_uri(), fam), kind, (fam, name))
        self.assertIsNone(apps.kind("http://example.org/a.deb", "debian"))
        with self.assertRaises(OSError):
            apps.package_info(self.file("bad.deb"), "debian")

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
        self.assertIsNone(apps.package_of(self.file("plain.desktop")))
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
