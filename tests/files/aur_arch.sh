#!/bin/bash
# lumen_aur on a real Arch, as root, with a user to build as (the CI's Arch container): a PKGBUILD that needs a
# package of the repositories is read, its needs found with pacman, built with makepkg as the user and installed
# with pacman, as lumen-files does it. The AUR itself is asked once; if the network fails, that case only says so.
#
#   tests/files/aur_arch.sh PREFIX USER
set -u
PREFIX=${1:-/usr} BUILDER=${2:-builder}
export PYTHONPATH=$PREFIX/share/lumen-wm
n=0 fails=0
ok() { n=$((n + 1)); if [ "$1" = 0 ]; then echo "ok $n - $2"; else fails=$((fails + 1)); echo "not ok $n - $2"; fi; }
python3 -m unittest discover -s "$(dirname "$0")" -p 'aur_test.py' || exit 1
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/src" "$WORK/cache"
pacman -R --noconfirm cowsay >/dev/null 2>&1
cat >"$WORK/src/PKGBUILD" <<'EOF'
pkgname=lumen-aur-probe
pkgver=1.0
pkgrel=1
pkgdesc="A probe for lumen-files' AUR builds"
arch=(any)
depends=(cowsay)
package() {
  install -Dm644 /dev/null "$pkgdir/usr/share/lumen-aur-probe/here"
}
EOF
chown -R "$BUILDER" "$WORK"
run() {     # python as the builder, so the cache and the build are theirs
    su "$BUILDER" -c "PYTHONPATH=$PYTHONPATH XDG_CACHE_HOME=$WORK/cache python3 -c '$1'"
}
plan=$(run 'import lumen_aur as a
folder = a.prepare("'"$WORK"'/src/PKGBUILD")
p = a.resolve(folder)
print(folder, [b.base for b in p.builds], p.repo, p.missing, [[b.base for b in l] for l in a.layers(p.builds)])')
echo "# $plan"
case $plan in *"['lumen-aur-probe'] ['cowsay'] [] [['lumen-aur-probe']]") r=0 ;; *) r=1 ;; esac
ok $r "its needs are found: cowsay from the repositories"
folder=${plan%% *}
[ ! -e "$WORK/src/src" ] && [ -f "$folder/PKGBUILD" ]; ok $? "it is built in the cache, not where it was"
eval "$(python3 -c 'import lumen_aur as a, shlex; print("repo=(" + " ".join(map(shlex.quote, a.install_args(repo=["cowsay"]))) + ")")')"
"${repo[@]}" >/dev/null && pacman -Q cowsay >/dev/null; ok $? "the repository's ones are installed"
pacman -Qi cowsay | grep -q 'Install Reason *: Installed as a dependency'; ok $? "as dependencies"
su "$BUILDER" -c "cd $folder && PKGDEST=$folder/out $(python3 -c 'import lumen_aur as a; print(" ".join(a.build_args()))')" \
    >"$WORK/build.log" 2>&1
r=$?; [ $r = 0 ] || tail -20 "$WORK/build.log"; ok $r "makepkg builds it as the user"
built=$(python3 -c 'import lumen_aur, sys; p = lumen_aur.Pkg(sys.argv[1], {}); print(" ".join(lumen_aur.built(p)))' "$folder")
eval "$(python3 -c 'import lumen_aur as a, shlex, sys; print("cmd=(" + " ".join(map(shlex.quote, a.install_args(targets=sys.argv[1:]))) + ")")' $built)"
"${cmd[@]}" >/dev/null && [ -f /usr/share/lumen-aur-probe/here ]; ok $? "and pacman installs what it built"
pacman -R --noconfirm lumen-aur-probe cowsay >/dev/null 2>&1
found=$(run 'import lumen_aur as a
try:
    print(a.Query().aur(["yay"]).get("yay", {}).get("PackageBase"))
except OSError as e:
    print("offline", e)')
case $found in yay) ok 0 "the AUR answers" ;; offline*) echo "# the AUR could not be asked: $found" ;; *) ok 1 "the AUR answers ($found)" ;; esac
echo "1..$n"
[ "$fails" = 0 ]
