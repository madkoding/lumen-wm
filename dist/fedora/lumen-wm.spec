# Lumen for Fedora (and RHEL, Rocky, Alma…), from a tarball of the source:
#   git archive --prefix=lumen-wm-3.7/ -o ~/rpmbuild/SOURCES/lumen-wm-3.7.tar.gz HEAD
#   sudo dnf builddep dist/fedora/lumen-wm.spec
#   rpmbuild -bb dist/fedora/lumen-wm.spec
# The Wayland backend is built with --with wayland, where the release has wlroots 0.17 (wlroots0.17-devel: Fedora 44
# and older); without it, Lumen is built for X11 alone.
%bcond wayland 0
Name:           lumen-wm
Version:        3.7
Release:        1%{?dist}
Summary:        A light, fast window manager with a floating shelf and colour themes
License:        GPL-2.0-or-later
URL:            https://github.com/madkoding/lumen-wm
Source0:        %{name}-%{version}.tar.gz

BuildRequires:  gcc meson ninja-build pkgconf-pkg-config gettext cmake uthash-devel libev-devel
BuildRequires:  pkgconfig(glib-2.0) pkgconfig(gio-2.0) pkgconfig(libxml-2.0) pkgconfig(pango)
BuildRequires:  pkgconfig(pangocairo) pkgconfig(cairo) pkgconfig(cairo-xlib) pkgconfig(x11) pkgconfig(xext)
BuildRequires:  pkgconfig(xrandr) pkgconfig(xinerama) pkgconfig(xcursor) pkgconfig(xau) pkgconfig(xkbcommon)
BuildRequires:  pkgconfig(imlib2) pkgconfig(librsvg-2.0) pkgconfig(sm) pkgconfig(ice) pkgconfig(xtst)
BuildRequires:  pkgconfig(libstartup-notification-1.0)
# lumen-compositor
BuildRequires:  pkgconfig(libconfig) pkgconfig(epoxy) pkgconfig(libpcre2-8) pkgconfig(dbus-1) pkgconfig(libdrm)
BuildRequires:  pkgconfig(pixman-1) pkgconfig(x11-xcb) pkgconfig(xcb) pkgconfig(xcb-composite)
BuildRequires:  pkgconfig(xcb-damage) pkgconfig(xcb-glx) pkgconfig(xcb-image) pkgconfig(xcb-present)
BuildRequires:  pkgconfig(xcb-randr) pkgconfig(xcb-render) pkgconfig(xcb-renderutil) pkgconfig(xcb-shape)
BuildRequires:  pkgconfig(xcb-sync) pkgconfig(xcb-util) pkgconfig(xcb-xfixes)
%if %{with wayland}
BuildRequires:  pkgconfig(wlroots) pkgconfig(wayland-server) pkgconfig(wayland-client)
BuildRequires:  pkgconfig(wayland-protocols) pkgconfig(wayland-scanner) pkgconfig(xcb-icccm) pkgconfig(xcb-ewmh)
%endif
BuildRequires:  systemd-rpm-macros

Requires:       python3 python3-gobject python3-cairo gtk3
Recommends:     xdotool xinput xset setxkbmap xrandr upower papirus-icon-theme vte291 gtksourceview4 xclip
Suggests:       picom nitrogen ffmpeg-free
Provides:       openbox = %{version}-%{release}
Conflicts:      openbox

%description
Lumen is a fork of Openbox for X11 and Wayland: the same speed, themes and rc.xml, plus a floating shelf,
notifications, a start menu, one settings window, a file manager, a terminal and a compositor of its own.

%prep
%autosetup

%build
%meson -Dwayland=%{?with_wayland:enabled}%{!?with_wayland:disabled} \
       -Dxwayland=%{?with_wayland:enabled}%{!?with_wayland:disabled}
%meson_build

%check
%meson_test

%install
%meson_install
%find_lang %{name}

%files -f %{name}.lang
%license COPYING
%{_bindir}/*
%{_libdir}/*.so*
%{_libdir}/pkgconfig/*.pc
%{_includedir}/openbox/
%{_libexecdir}/*
%{_datadir}/%{name}/
%{_datadir}/applications/*.desktop
%{_datadir}/xsessions/*.desktop
%if %{with wayland}
%{_datadir}/wayland-sessions/*.desktop
%endif
%{_datadir}/gnome/wm-properties/*
%{_datadir}/gnome-session/sessions/*
%{_datadir}/pixmaps/*
%{_datadir}/themes/*
%{_mandir}/man1/*
%{_docdir}/%{name}/
%{_unitdir}/*.service
%config(noreplace) %{_sysconfdir}/xdg/*

%changelog
* Fri Dec 18 2026 Lumen <lumen-wm@users.noreply.github.com> - 3.7-1
- Lumen from git
