#!/usr/bin/env python3
import subprocess
import threading
import tempfile
import json
import base64
import os
import sys

CONFIG_DIR = os.path.expanduser("~/.config/vpn-client")
CONFIG_FILE = os.path.join(CONFIG_DIR, "credentials.json")

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")
from gi.repository import Gtk, GLib, Gio
from gi.repository import AyatanaAppIndicator3 as AppIndicator3


ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".vpn_icons")


def _create_icons():
    """Create simple SVG icons for the tray."""
    os.makedirs(ICON_DIR, exist_ok=True)
    icons = {
        "vpn-off": ("#cc0000", "0.3"),
        "vpn-connecting": ("#e6a800", "0.6"),
        "vpn-on": ("#2ecc40", "1.0"),
    }
    for name, (color, opacity) in icons.items():
        path = os.path.join(ICON_DIR, f"{name}.svg")
        if not os.path.exists(path):
            svg = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="22" height="22">'
                f'<rect x="2" y="2" width="18" height="18" rx="4" '
                f'fill="{color}" opacity="{opacity}"/>'
                f'<text x="11" y="16" text-anchor="middle" '
                f'font-size="12" font-weight="bold" fill="white">V</text></svg>'
            )
            with open(path, "w") as f:
                f.write(svg)
    return ICON_DIR


class VPNClient:
    def __init__(self):
        self.process = None
        self.connected = False
        self.auth_file = None
        self.icon_dir = _create_icons()

        self._build_indicator()
        self._build_window()
        self._load_credentials()

    # --- Tray indicator ---
    def _build_indicator(self):
        self.indicator = AppIndicator3.Indicator.new(
            "vpn-client",
            os.path.join(self.icon_dir, "vpn-off"),
            AppIndicator3.IndicatorCategory.APPLICATION_STATUS,
        )
        self.indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
        self.indicator.set_title("VPN Client")

        menu = Gtk.Menu()

        self.menu_toggle = Gtk.MenuItem(label="Abrir panel")
        self.menu_toggle.connect("activate", self._on_toggle_window)
        menu.append(self.menu_toggle)

        self.menu_status = Gtk.MenuItem(label="Estado: Desconectado")
        self.menu_status.set_sensitive(False)
        menu.append(self.menu_status)

        menu.append(Gtk.SeparatorMenuItem())

        item_quit = Gtk.MenuItem(label="Salir")
        item_quit.connect("activate", self._on_quit)
        menu.append(item_quit)

        menu.show_all()
        self.indicator.set_menu(menu)

    # --- Main window ---
    def _build_window(self):
        self.window = Gtk.Window(title="OpenVPN Client")
        self.window.set_default_size(560, 440)
        self.window.set_resizable(False)
        self.window.connect("delete-event", self._on_hide_window)

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        vbox.set_margin_top(10)
        vbox.set_margin_bottom(10)
        vbox.set_margin_start(10)
        vbox.set_margin_end(10)
        self.window.add(vbox)

        # --- Config section ---
        frame_cfg = Gtk.Frame(label=" Configuración ")
        vbox.pack_start(frame_cfg, False, False, 0)

        grid = Gtk.Grid(column_spacing=8, row_spacing=6)
        grid.set_margin_top(8)
        grid.set_margin_bottom(8)
        grid.set_margin_start(8)
        grid.set_margin_end(8)
        frame_cfg.add(grid)

        grid.attach(Gtk.Label(label="Archivo .ovpn:", halign=Gtk.Align.START), 0, 0, 1, 1)
        self.entry_config = Gtk.Entry(hexpand=True)
        # Auto-fill if there's an .ovpn file in ~/Descargas
        descargas = os.path.expanduser("~/Descargas")
        ovpn_files = [f for f in os.listdir(descargas) if f.endswith(".ovpn")] if os.path.isdir(descargas) else []
        if ovpn_files:
            self.entry_config.set_text(os.path.join(descargas, ovpn_files[0]))
        grid.attach(self.entry_config, 1, 0, 1, 1)

        btn_browse = Gtk.Button(label="...")
        btn_browse.connect("clicked", self._on_browse)
        grid.attach(btn_browse, 2, 0, 1, 1)

        grid.attach(Gtk.Label(label="Usuario:", halign=Gtk.Align.START), 0, 1, 1, 1)
        self.entry_user = Gtk.Entry(hexpand=True)
        grid.attach(self.entry_user, 1, 1, 2, 1)

        grid.attach(Gtk.Label(label="Contraseña:", halign=Gtk.Align.START), 0, 2, 1, 1)
        self.entry_pass = Gtk.Entry(hexpand=True, visibility=False, input_purpose=Gtk.InputPurpose.PASSWORD)
        grid.attach(self.entry_pass, 1, 2, 2, 1)

        self.chk_remember = Gtk.CheckButton(label="Recordar credenciales")
        grid.attach(self.chk_remember, 1, 3, 2, 1)

        # --- Buttons + status ---
        hbox = Gtk.Box(spacing=8)
        vbox.pack_start(hbox, False, False, 0)

        self.btn_connect = Gtk.Button(label="Conectar")
        self.btn_connect.connect("clicked", self._on_connect)
        hbox.pack_start(self.btn_connect, False, False, 0)

        self.btn_disconnect = Gtk.Button(label="Desconectar", sensitive=False)
        self.btn_disconnect.connect("clicked", self._on_disconnect)
        hbox.pack_start(self.btn_disconnect, False, False, 0)

        self.lbl_status = Gtk.Label(label="  Desconectado", halign=Gtk.Align.END, hexpand=True)
        self.lbl_status.override_color(Gtk.StateFlags.NORMAL, _color("red"))
        hbox.pack_start(self.lbl_status, True, True, 0)

        # --- Log ---
        frame_log = Gtk.Frame(label=" Log ")
        vbox.pack_start(frame_log, True, True, 0)

        scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        scroll.set_min_content_height(180)
        frame_log.add(scroll)

        self.textbuf = Gtk.TextBuffer()
        self.textview = Gtk.TextView(buffer=self.textbuf, editable=False, cursor_visible=False)
        self.textview.set_monospace(True)
        scroll.add(self.textview)

        self.window.show_all()

    # --- Helpers ---
    def _log(self, msg):
        GLib.idle_add(self._append_log, msg)

    def _append_log(self, msg):
        end = self.textbuf.get_end_iter()
        self.textbuf.insert(end, msg + "\n")
        end = self.textbuf.get_end_iter()
        self.textview.scroll_to_iter(end, 0.0, False, 0.0, 0.0)

    def _set_status(self, text, color, icon_name):
        GLib.idle_add(self._update_status, text, color, icon_name)

    def _update_status(self, text, color, icon_name):
        self.lbl_status.set_text(f"  {text}")
        self.lbl_status.override_color(Gtk.StateFlags.NORMAL, _color(color))
        self.indicator.set_icon_full(os.path.join(self.icon_dir, icon_name), text)
        self.menu_status.set_label(f"Estado: {text}")

    # --- Callbacks ---
    def _on_browse(self, _btn):
        dlg = Gtk.FileChooserDialog(
            title="Seleccionar archivo OpenVPN",
            parent=self.window,
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        filt = Gtk.FileFilter()
        filt.set_name("OpenVPN (*.ovpn, *.conf)")
        filt.add_pattern("*.ovpn")
        filt.add_pattern("*.conf")
        dlg.add_filter(filt)
        dlg.set_current_folder(os.path.expanduser("~/Descargas"))

        if dlg.run() == Gtk.ResponseType.OK:
            self.entry_config.set_text(dlg.get_filename())
        dlg.destroy()

    def _on_connect(self, _btn):
        config = self.entry_config.get_text().strip()
        user = self.entry_user.get_text().strip()
        password = self.entry_pass.get_text()

        if not config or not os.path.isfile(config):
            self._dialog("Error", "Selecciona un archivo .ovpn válido.")
            return
        if not user or not password:
            self._dialog("Error", "Introduce usuario y contraseña.")
            return

        self._save_credentials()

        sudo_pass = self._ask_sudo_password()
        if sudo_pass is None:
            return

        self.btn_connect.set_sensitive(False)
        self.btn_disconnect.set_sensitive(True)
        self._set_status("Conectando...", "orange", "vpn-connecting")
        self._log("--- Iniciando conexión ---")

        # Write credentials to a secure temp file
        fd, self.auth_file = tempfile.mkstemp(prefix=".ovpn_auth_", dir="/tmp")
        with os.fdopen(fd, "w") as f:
            f.write(f"{user}\n{password}\n")
        os.chmod(self.auth_file, 0o600)

        thread = threading.Thread(target=self._run_openvpn, args=(config, sudo_pass), daemon=True)
        thread.start()

    def _ask_sudo_password(self):
        dlg = Gtk.Dialog(
            title="Autenticación",
            parent=self.window,
            modal=True,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OK, Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)

        box = dlg.get_content_area()
        box.set_margin_top(10)
        box.set_margin_bottom(10)
        box.set_margin_start(10)
        box.set_margin_end(10)
        box.set_spacing(8)

        box.add(Gtk.Label(label="Introduce tu contraseña de sistema:", halign=Gtk.Align.START))
        entry = Gtk.Entry(visibility=False, input_purpose=Gtk.InputPurpose.PASSWORD)
        entry.connect("activate", lambda _: dlg.response(Gtk.ResponseType.OK))
        box.add(entry)

        dlg.show_all()
        resp = dlg.run()
        password = entry.get_text()
        dlg.destroy()

        if resp == Gtk.ResponseType.OK and password:
            return password
        return None

    def _on_disconnect(self, _btn=None):
        if self.process:
            self._log("--- Desconectando ---")
            try:
                subprocess.run(["sudo", "-S", "kill", str(self.process.pid)],
                               input=f"{self._sudo_pass}\n", text=True, check=False)
            except Exception:
                pass
        self._cleanup_auth()

    def _on_toggle_window(self, _item):
        if self.window.get_visible():
            self.window.hide()
            self.menu_toggle.set_label("Abrir panel")
        else:
            self.window.show_all()
            self.window.present()
            self.menu_toggle.set_label("Ocultar panel")

    def _on_hide_window(self, _win, _event):
        self.window.hide()
        self.menu_toggle.set_label("Abrir panel")
        return True  # prevent destroy

    def _on_quit(self, _item):
        self._on_disconnect()
        Gtk.main_quit()

    # --- OpenVPN process ---
    def _run_openvpn(self, config, sudo_pass):
        self._sudo_pass = sudo_pass
        cmd = [
            "sudo", "-S", "openvpn",
            "--config", config,
            "--auth-user-pass", self.auth_file,
            "--verb", "3",
            "--auth-nocache",
        ]

        try:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            self.process.stdin.write(sudo_pass + "\n")
            self.process.stdin.flush()

            for line in self.process.stdout:
                line = line.rstrip()
                self._log(line)

                if "Initialization Sequence Completed" in line:
                    self.connected = True
                    self._set_status("Conectado", "green", "vpn-on")
                    self._cleanup_auth()

                elif "AUTH_FAILED" in line:
                    self._set_status("Auth fallida", "red", "vpn-off")
                    self._log("ERROR: El servidor rechazó las credenciales.")

            self.process.wait()

        except Exception as e:
            self._log(f"Error: {e}")
        finally:
            self._cleanup_auth()
            self._sudo_pass = None
            self.connected = False
            self.process = None
            self._set_status("Desconectado", "red", "vpn-off")
            GLib.idle_add(self._reset_buttons)

    def _reset_buttons(self):
        self.btn_connect.set_sensitive(True)
        self.btn_disconnect.set_sensitive(False)

    def _cleanup_auth(self):
        if self.auth_file and os.path.exists(self.auth_file):
            try:
                os.remove(self.auth_file)
            except OSError:
                pass
            self.auth_file = None

    def _load_credentials(self):
        if not os.path.isfile(CONFIG_FILE):
            return
        try:
            with open(CONFIG_FILE) as f:
                data = json.load(f)
            self.entry_user.set_text(data.get("user", ""))
            pw = data.get("password", "")
            if pw:
                self.entry_pass.set_text(base64.b64decode(pw).decode())
            self.chk_remember.set_active(True)
        except Exception:
            pass

    def _save_credentials(self):
        if self.chk_remember.get_active():
            os.makedirs(CONFIG_DIR, mode=0o700, exist_ok=True)
            data = {
                "user": self.entry_user.get_text().strip(),
                "password": base64.b64encode(self.entry_pass.get_text().encode()).decode(),
            }
            with open(CONFIG_FILE, "w") as f:
                json.dump(data, f)
            os.chmod(CONFIG_FILE, 0o600)
        elif os.path.isfile(CONFIG_FILE):
            os.remove(CONFIG_FILE)

    def _dialog(self, title, msg):
        dlg = Gtk.MessageDialog(
            parent=self.window,
            modal=True,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK,
            text=title,
        )
        dlg.format_secondary_text(msg)
        dlg.run()
        dlg.destroy()


def _color(name):
    from gi.repository import Gdk
    c = Gdk.RGBA()
    c.parse(name)
    return c


def main():
    app = VPNClient()
    try:
        Gtk.main()
    except KeyboardInterrupt:
        app._on_quit(None)


if __name__ == "__main__":
    main()
