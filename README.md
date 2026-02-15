# VPN Client for Linux

Lightweight GUI client to connect to OpenVPN servers on Linux. Features a system tray icon, real-time log output, and credential saving.

*[Leer en español](#español)*

## Requirements

- Python 3
- OpenVPN
- GTK 3
- libayatana-appindicator

### Install dependencies (Debian/Ubuntu)

```bash
sudo apt install openvpn python3-gi gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1
```

### Install dependencies (Fedora)

```bash
sudo dnf install openvpn python3-gobject gtk3 libayatana-appindicator-gtk3
```

### Install dependencies (Arch)

```bash
sudo pacman -S openvpn python-gobject gtk3 libayatana-appindicator
```

## Usage

```bash
python3 vpn-connect.py
```

1. Select your `.ovpn` configuration file (it auto-searches in `~/Descargas`).
2. Enter your username and password.
3. Check **"Recordar credenciales"** if you want them saved for next time.
4. Click **Conectar**.

The app minimizes to the system tray when the window is closed. From the tray icon you can check the status, open the panel, or quit.

## Credential storage

If you enable "Recordar credenciales", the username and password are saved to:

```
~/.config/vpn-client/credentials.json
```

The directory has `700` permissions and the file `600` (read/write only for your user). Unchecking the box and connecting deletes the file.

## Structure

```
vpn-connect.py   # Main application
.vpn_icons/      # Auto-generated SVG icons
```

## License

MIT

---

## Español

# VPN Client para Linux

Cliente gráfico ligero para conectarse a servidores OpenVPN en Linux. Incluye icono en la bandeja del sistema, log en tiempo real y opción de guardar credenciales.

### Requisitos

- Python 3
- OpenVPN
- GTK 3
- libayatana-appindicator

Las dependencias se instalan igual que en la sección de arriba.

### Uso

```bash
python3 vpn-connect.py
```

1. Selecciona tu archivo de configuración `.ovpn` (se busca automáticamente en `~/Descargas`).
2. Introduce tu usuario y contraseña.
3. Marca **"Recordar credenciales"** si quieres que se guarden para la próxima vez.
4. Pulsa **Conectar**.

La aplicación se minimiza a la bandeja del sistema al cerrar la ventana. Desde el icono de la bandeja puedes ver el estado, abrir el panel o salir.

### Almacenamiento de credenciales

Si activas "Recordar credenciales", el usuario y la contraseña se guardan en:

```
~/.config/vpn-client/credentials.json
```

El directorio tiene permisos `700` y el archivo `600` (solo lectura/escritura para tu usuario). Desmarcar la casilla y conectar elimina el archivo.
