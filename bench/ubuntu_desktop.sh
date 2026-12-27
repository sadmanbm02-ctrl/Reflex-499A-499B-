# The test desktop of DeskBench-50 on Ubuntu: a virtual 1280x800 screen with an Xfce panel and
# GNOME apps. Use it in the account "bench" of the test system, in the shell that runs the benchmark:
#
#     source bench/ubuntu_desktop.sh && python -m bench.run --real
#
# The variables keep every program on the virtual screen. Under WSL they would otherwise open on
# the Windows desktop.
unset WAYLAND_DISPLAY PULSE_SERVER
export XDG_RUNTIME_DIR="/run/user/$(id -u)" DISPLAY=:99 GDK_BACKEND=x11 XDG_SESSION_TYPE=x11
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
export XDG_SESSION_CLASS=user             # without it the file search does not start, and every
                                         # open or save window waits 2 minutes for it
export XDG_CURRENT_DESKTOP=ubuntu:GNOME # GNOME Settings starts only when it finds this
export PATH="$HOME/.local/bin:$PATH"     # the browser

wait_for() { for _ in $(seq 100); do "$@" > /dev/null 2>&1 && return; sleep 0.1; done; }

if ! pgrep -u "$(id -u)" -x Xvfb > /dev/null; then
    [ -f ~/.reflex-bench ] || { echo "Not the test account (python -m bench.machine --init)"; return 1; }
    # What the apps remember of earlier runs goes: the list of bench/machine.py.
    pkill -u "$(id -u)" -x 'dconf-service|gvfsd-metadata'
    rm -rf ~/.cache/bench-clean ~/.config/dconf ~/.config/google-chrome-for-testing/Default \
        ~/.config/gtk-3.0 ~/.config/libreoffice ~/.config/nautilus ~/.config/pavucontrol.ini \
        ~/.local/share/gvfs-metadata ~/.local/share/nautilus ~/.local/share/org.gnome.TextEditor
    xfconf=~/.config/xfce4/xfconf/xfce-perchannel-xml office=~/.config/libreoffice/4/user
    mkdir -p ~/.config/pipewire/pipewire.conf.d ~/.cache ~/.local/bin ~/.local/share/applications \
        "$xfconf" "$office"
    # Playwright's Chromium is the browser, and every icon on the screen opens one of the test apps.
    # A reset ends it like a crash, so no "Restore pages?" either. Nothing is stored on the disk: a
    # page from an earlier run would open without a visit to the site, and the task would not count.
    printf '#!/bin/sh\nexec %s --ozone-platform=x11 %s "$@"\n' \
        ~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome \
        "--no-first-run --no-default-browser-check --hide-crash-restore-bubble --disable-infobars --disk-cache-dir=/dev/null" \
        > ~/.local/bin/chromium
    chmod +x ~/.local/bin/chromium
    cat > ~/.local/share/applications/chromium.desktop << APP
[Desktop Entry]
Type=Application
Name=Chromium
Exec=$HOME/.local/bin/chromium %U
Icon=web-browser
Categories=Network;WebBrowser;
MimeType=text/html;x-scheme-handler/http;x-scheme-handler/https;
APP
    xdg-settings set default-web-browser chromium.desktop
    gio mime text/plain org.gnome.TextEditor.desktop > /dev/null  # as on any Ubuntu; else Writer
    printf 'WebBrowser=chromium\nFileManager=nautilus\nTerminalEmulator=gnome-terminal\n' \
        > ~/.config/xfce4/helpers.rc
    sed 's/xfce4-terminal-emulator/org.gnome.Terminal/; s/xfce4-file-manager/org.gnome.Nautilus/
         s/xfce4-web-browser/chromium/; s/xfce4-appfinder/org.gnome.TextEditor/' \
        /etc/xdg/xfce4/panel/default.xml > "$xfconf/xfce4-panel.xml"
    # No welcome window, tips or crash recovery in LibreOffice: a reset ends it like a crash.
    {
        echo '<?xml version="1.0" encoding="UTF-8"?><oor:items' \
            'xmlns:oor="http://openoffice.org/2001/registry"' \
            'xmlns:xs="http://www.w3.org/2001/XMLSchema"' \
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        while read -r path name value; do
            echo "<item oor:path=\"/org.openoffice.$path\"><prop oor:name=\"$name\"" \
                "oor:op=\"fuse\"><value>$value</value></prop></item>"
        done << 'LIST'
Office.Common/Misc FirstRun false
Office.Common/Misc ShowTipOfTheDay false
Office.Common/Misc SymbolStyle colibre
Office.Recovery/AutoSave Enabled false
Office.Recovery/RecoveryInfo Enabled false
Setup/Product ooSetupLastVersion 99.9
LIST
        echo '</oor:items>'
    } > "$office/registrymodifications.xcu"
    # A sound output without a sound card, so that the volume is real.
    cat > ~/.config/pipewire/pipewire.conf.d/speaker.conf << 'CONF'
context.objects = [ { factory = adapter args = {
    factory.name = support.null-audio-sink  node.name = speaker  node.description = "Speaker"
    media.class = Audio/Sink  object.linger = true  audio.position = [ FL FR ] } } ]
CONF
    setsid Xvfb :99 -screen 0 1280x800x24 -nolisten tcp > ~/.cache/xvfb.log 2>&1 &
    wait_for test -S /tmp/.X11-unix/X99
    systemctl --user unset-environment WAYLAND_DISPLAY PULSE_SERVER
    dbus-update-activation-environment --systemd DISPLAY GDK_BACKEND XDG_SESSION_TYPE \
        XDG_SESSION_CLASS XDG_CURRENT_DESKTOP PATH
    # At some starts WSL is first and puts a link to its own sound server where ours belongs. Then
    # the apps change that one, and the checks look at ours.
    if [ -L "$XDG_RUNTIME_DIR/pulse/native" ]; then
        systemctl --user stop pipewire-pulse.socket pipewire-pulse.service
        rm -f "$XDG_RUNTIME_DIR"/pulse/{native,pid}
        systemctl --user start pipewire-pulse.socket
    fi
    systemctl --user restart pipewire pipewire-pulse wireplumber
    wait_for wpctl get-volume @DEFAULT_AUDIO_SINK@
    for theme in IconThemeName ThemeName; do
        xfconf-query -c xsettings -p /Net/$theme -n -t string -s Adwaita
    done
    xfconf-query -c xfwm4 -p /general/workspace_count -n -t int -s 1
    xfconf-query -c xfce4-desktop -p /desktop-icons/file-icons/show-removable -n -t bool -s false
    gsettings set org.gnome.desktop.interface icon-theme Adwaita
    gsettings set org.gnome.desktop.interface toolkit-accessibility true
    gsettings set org.gnome.TextEditor restore-session false
    # The save window is made for bigger screens: its Save button was below the edge of this one.
    # It uses a stored size only if there is a stored position too.
    gsettings set org.gtk.Settings.FileChooser window-size '(900, 560)'
    gsettings set org.gtk.Settings.FileChooser window-position '(190, 100)'
    # The Super key opens the menu, as on any Ubuntu.
    xfconf-query -c xfce4-keyboard-shortcuts -p /commands/custom/Super_L -n -t string \
        -s xfce4-popup-applicationsmenu
    # Started in the home folder, because a terminal opened from the panel starts where the panel did.
    for program in xfsettingsd "xfwm4 --compositor=off" xfdesktop xfce4-panel; do
        (cd && exec setsid $program >> ~/.cache/desktop.log 2>&1) &
    done
fi
