# lumen-files packages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** preview, optional dependencies, and AUR builds in lumen-files' installer.

**Architecture:** GTK-free logic in `lumen_distro` (preview, optional deps, install args) and `lumen_aur` (sources,
.SRCINFO/PKGBUILD reading, resolution, layers, build and install commands); dialogs in `lumen_files_install`.

**Tech Stack:** Python 3, GTK 3, GtkSourceView 4, dpkg/apt, rpm/dnf/zypper, pacman/makepkg, AUR RPC v5.

**Spec:** `docs/superpowers/specs/2026-12-18-files-packages-design.md`

## Global Constraints

- Nothing is removed unless the person ticks it; nothing in a PKGBUILD runs before every tab was seen.
- Only aur.archlinux.org is contacted, and only for an AUR source.
- Strings through gettext, Spanish in `po/es.po`.

## Review Focus

- A dependency with a version (`foo>=1.2`, `foo (>= 1)`) or alternatives (`a | b`): the name alone is looked up — distro_test, aur_test.
- A PKGBUILD with arrays over several lines, comments and quotes and no .SRCINFO — aur_test.
- A cycle between AUR packages, or a dependency found nowhere: an error naming it, nothing built — aur_test.
- A snapshot whose files would land outside its folder (`../`): refused — aur_test.
- An apt simulation that fails (unmet dependencies): its message shown, Install off — distro_test.

---

### Task 1: `lumen_distro` — `optional_deps(path, fam) -> [(name, why, ticked)]`, `preview_args(path, fam, optional) -> argv|None`,
`read_preview(text, fam) -> {"install": [...], "remove": [...]}`, `declared_conflicts(path, fam) -> [installed names]`,
`install_args(path, fam, optional=(), remove=False)`. Tests in `tests/setup/distro_test.py` (samples of each tool's
output; a real `.deb` when dpkg-deb is there). Commit.

### Task 2: `lumen_aur` — `source(path) -> kind|None`, `unpack(path, into) -> dir`, `read(dir) -> Pkg`,
`resolve(dir, query, fetch) -> Plan`, `layers(builds) -> [[Pkg]]`, `build_args()`, `install_args(files, deps, repo)`.
Tests in `tests/files/aur_test.py` with a fake query; a real build in the Arch CI container. Commit.

### Task 3: dialogs — Install gains the preview, the boxes and the removal tick; `BuildAur` reviews, builds and installs.
`apps.kind` gives "aur" on Arch. Screenshots on Xvfb, Spanish, docs. Commit, push, PR.
