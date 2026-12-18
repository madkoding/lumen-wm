# lumen-files: what a package changes, its optional dependencies, and the AUR

## Intent

Installing a package dropped on Applications should say, before anything happens, what else it brings and what it
would remove, and let the person choose its optional dependencies. On Arch, a package from the AUR should be
installable the same way: each PKGBUILD read before anything is built, then all of them built and installed together.

## Goals

- **Preview** (every family): the packages installed along with it and the ones removed. When something would be
  removed, Install stays off until "Remove them to install it" is ticked; otherwise nothing is ever removed (as now).
- **Optional dependencies** with check boxes: Debian's Recommends (ticked) and Suggests, Fedora/openSUSE's weak
  dependencies (recommends ticked, suggests not), Arch's optdepends (not ticked); only those not installed yet. The
  ticked ones are installed with the package, as dependencies; the preview follows the boxes.
- **AUR** (Arch): a PKGBUILD, a folder with one (a `git clone` of the AUR) or the AUR's snapshot `.tar.gz`, dropped on
  Applications. Lumen reads its `.SRCINFO` (or the PKGBUILD's arrays, without running it), finds what it needs: in the
  repositories, installed already, or in the AUR (fetched from aur.archlinux.org, recursively). Each PKGBUILD shows in
  a tab of its own; Build stays off until every tab was seen. Then: repository dependencies installed as
  dependencies, the AUR ones built with `makepkg` as the user in the order they need, each layer installed with one
  `pacman -U` (the AUR dependencies `--asdeps`), the log on screen, the applications linked in Applications.

## Non-goals

- No AUR search or store; no updates of AUR packages.
- No preview where the system tool can't make one without being administrator (dnf, zypper): then only the conflicts
  the package declares are shown.

## Approaches

Picked: the person's proposal as stated; the logic goes in GTK-free modules (`lumen_distro` for the preview and the
optional dependencies, a new `lumen_aur` for the AUR) and the dialogs in `lumen_files_install`. Running `makepkg
--printsrcinfo` to read a PKGBUILD was rejected: it runs the PKGBUILD before the person read it.

## Builder's calls

- Debian: `apt-get -s` as the user for the preview; `--no-install-recommends` plus the ticked ones, so Recommends stay
  installed by default as before. Arch: `pacman -U --print`; conflicts from `Conflicts With`, installed ones removed with
  `--ask=4` only when allowed.
- AUR snapshots and builds live in `~/.cache/lumen-files/aur/<base>`.
