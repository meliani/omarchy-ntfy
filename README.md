# ntfy for Omarchy

Your [ntfy](https://ntfy.sh) push channels on the Omarchy desktop, managed from the bar.

![ntfy panel](preview.png)

- **Pause / resume** the subscriber (switch in the panel, or right click on the icon)
- **Switch each topic on or off** without losing it
- **Add** a topic (`name` on your default server, or `https://server/topic` for another one)
- **Remove** a topic
- **Send a test** message to a topic

Messages arrive as normal desktop notifications, so any notification history widget keeps them.

## Install

1. Install the official ntfy CLI. On Arch it is in the AUR:
   ```bash
   yay -S ntfysh
   ```
2. Install the plugin:
   ```bash
   omarchy plugin add https://github.com/meliani/omarchy-ntfy --enable
   ```
   Update with `omarchy plugin update meliani.ntfy`, remove with `omarchy plugin remove meliani.ntfy`.
3. Open the panel. If no subscriber is set up yet, press **Set up**: it creates
   `~/.config/ntfy/client.yml` (default server `https://ntfy.sh`) and a systemd user unit
   `ntfy-client.service` that starts with your session.

## Your own server and credentials

Edit `~/.config/ntfy/client.yml` once (it stays `chmod 600`):

```yaml
default-host: https://ntfy.example.org
default-user: alice
default-password: "your-password"   # or: default-token: tk_...
```

The plugin only edits the `subscribe:` block. A topic on another server is added with an empty
`user`/`password`, so your credentials are never sent to a server they do not belong to. A topic
switched off stays in the file, commented with `#off `.

## How it works

`ntfyctl.py` (Python standard library only) reads and edits the config, drives
`ntfy-client.service` through `systemctl --user` and prints a JSON status. The widget calls it
with fixed arguments, never through a shell. Run it yourself:

```bash
python3 ntfyctl.py status
python3 ntfyctl.py add backups
python3 ntfyctl.py disable backups
python3 ntfyctl.py test backups "Title" "Message"
```

Tests: `python3 -m unittest discover -s tests`

## License

MIT
