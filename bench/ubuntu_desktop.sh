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
export XDG_CURRENT_DESKTOP=ubuntu:GNOME # GNOME Settings starts only when it finds this

if ! pgrep -u "$(id -u)" -x Xvfb > /dev/null; then
    mkdir -p ~/.config/pipewire/pipewire.conf.d ~/.cache
    # A sound output without a sound card, so that the volume is real.
    cat > ~/.config/pipewire/pipewire.conf.d/speaker.conf << 'CONF'
context.objects = [ { factory = adapter args = {
    factory.name = support.null-audio-sink  node.name = speaker  node.description = "Speaker"
    media.class = Audio/Sink  object.linger = true  audio.position = [ FL FR ] } } ]
CONF
    setsid Xvfb :99 -screen 0 1280x800x24 -nolisten tcp > ~/.cache/xvfb.log 2>&1 &
    for _ in $(seq 50); do [ -S /tmp/.X11-unix/X99 ] && break; sleep 0.1; done
    systemctl --user unset-environment WAYLAND_DISPLAY PULSE_SERVER
    dbus-update-activation-environment --systemd DISPLAY GDK_BACKEND XDG_SESSION_TYPE \
        XDG_CURRENT_DESKTOP
    systemctl --user restart pipewire pipewire-pulse wireplumber
    gsettings set org.gnome.desktop.interface toolkit-accessibility true
    gsettings set org.gnome.TextEditor restore-session false
    for program in xfsettingsd "xfwm4 --compositor=off" xfdesktop xfce4-panel; do
        setsid $program > ~/.cache/desktop.log 2>&1 &
    done
fi
