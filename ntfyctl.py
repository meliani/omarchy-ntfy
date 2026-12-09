#!/usr/bin/env python3
"""Manage the ntfy desktop subscriber: topics in client.yml, the systemd user unit, test messages.

Every command prints the status as JSON. Topics live in the `subscribe:` block of the ntfy client
config; a paused topic stays there, commented out with the "#off " prefix, so the file remains the
only source of truth and ntfy itself never sees it.
"""
import base64, json, os, re, subprocess, sys, tempfile, urllib.parse, urllib.request

CONFIG = os.environ.get("NTFY_CLIENT_CONFIG") or os.path.expanduser("~/.config/ntfy/client.yml")
UNIT = "ntfy-client.service"
OFF = "#off "
TOPIC_RE = re.compile(r"^[-_A-Za-z0-9]{1,64}$")
ENTRY_RE = re.compile(r"^(\s*)-\s*topic:\s*(.+?)\s*$")
DEFAULT_COMMAND = ("notify-send -a ntfy -u \"$([ \"$NTFY_PRIORITY\" -ge 4 ] && echo critical || echo normal)\""
                   " \"${NTFY_TITLE:-$NTFY_TOPIC}\" \"$NTFY_MESSAGE\"")
UNIT_TEXT = """[Unit]
Description=ntfy desktop subscriber
After=graphical-session.target network-online.target
PartOf=graphical-session.target

[Service]
ExecStart=/usr/bin/ntfy subscribe --from-config --config %h/.config/ntfy/client.yml
Restart=on-failure
RestartSec=10

[Install]
WantedBy=graphical-session.target
"""


def unquote(value):
    value = value.split(" #", 1)[0].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def valid_topic(topic):
    if TOPIC_RE.match(topic):
        return True
    url = urllib.parse.urlsplit(topic)
    return url.scheme == "https" and bool(url.hostname) and TOPIC_RE.match(url.path.strip("/") or "") is not None \
        and not url.query and not url.fragment and "@" not in url.netloc


class Config:
    def __init__(self, path=CONFIG):
        self.path = path
        self.lines = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.lines = f.read().splitlines()

    def default(self, key):
        for line in self.lines:
            m = re.match(r"^%s:\s*(.*)$" % re.escape(key), line)
            if m:
                return unquote(m.group(1))
        return ""

    def host(self):
        return (self.default("default-host") or "https://ntfy.sh").rstrip("/")

    def block(self):
        """(start, end) line indexes of the subscribe block body, appending the key if missing."""
        for i, line in enumerate(self.lines):
            if re.match(r"^subscribe:\s*$", line):
                end = i + 1
                while end < len(self.lines):
                    raw = self.lines[end]
                    body = raw[len(OFF):] if raw.startswith(OFF) else raw
                    if body.strip() and not body[0].isspace() and not body.startswith("-") and not body.startswith("#"):
                        break
                    end += 1
                return i + 1, end
        self.lines.append("subscribe:")
        return len(self.lines), len(self.lines)

    def entries(self):
        start, end = self.block()
        found, current = [], None
        for i in range(start, end):
            raw = self.lines[i]
            off = raw.startswith(OFF)
            body = raw[len(OFF):] if off else raw
            m = ENTRY_RE.match(body)
            if m:
                current = {"topic": unquote(m.group(2)), "enabled": not off, "lines": [i], "indent": len(m.group(1))}
                found.append(current)
            elif current and body.strip() and len(body) - len(body.lstrip()) > current["indent"] and off != current["enabled"]:
                current["lines"].append(i)
            elif body.strip():
                current = None
        return found

    def find(self, topic):
        for entry in self.entries():
            if entry["topic"] == topic:
                return entry
        raise SystemExit("unknown topic: " + topic)

    def set_enabled(self, topic, enabled):
        entry = self.find(topic)
        for i in entry["lines"]:
            line = self.lines[i]
            if enabled and line.startswith(OFF):
                self.lines[i] = line[len(OFF):]
            elif not enabled and not line.startswith(OFF):
                self.lines[i] = OFF + line

    def add(self, topic):
        if not valid_topic(topic):
            raise SystemExit("invalid topic: " + topic)
        if any(e["topic"] == topic for e in self.entries()):
            return
        entries = self.entries()
        end = entries[-1]["lines"][-1] + 1 if entries else self.block()[0]
        new = ["  - topic: " + topic]
        if "://" in topic and urllib.parse.urlsplit(topic).hostname != urllib.parse.urlsplit(self.host()).hostname:
            new += ['    user: ""', '    password: ""']  # never send our credentials to another server
        self.lines[end:end] = new

    def remove(self, topic):
        for i in reversed(self.find(topic)["lines"]):
            del self.lines[i]

    def save(self):
        folder = os.path.dirname(self.path)
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=".client.yml.")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines) + "\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)


def systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def service_state():
    if systemctl("cat", UNIT).returncode != 0:
        return "missing"
    return systemctl("is-active", UNIT).stdout.strip() or "unknown"


def restart_if_running():
    if service_state() == "active":
        systemctl("restart", UNIT)


def status(cfg=None, error=""):
    cfg = cfg or Config()
    host = cfg.host()
    topics = []
    for e in cfg.entries():
        url = e["topic"] if "://" in e["topic"] else host + "/" + e["topic"]
        parts = urllib.parse.urlsplit(url)
        topics.append({"topic": e["topic"], "name": parts.path.strip("/"), "host": parts.hostname or "", "enabled": e["enabled"]})
    return {"config": cfg.path, "configExists": os.path.exists(cfg.path), "host": urllib.parse.urlsplit(host).hostname or host,
            "service": service_state(), "topics": topics, "error": error}


def publish(cfg, topic, title, message):
    host = cfg.host()
    url = topic if "://" in topic else host + "/" + topic
    req = urllib.request.Request(url, data=message.encode("utf-8"), method="POST",
                                 headers={"User-Agent": "omarchy-ntfy", "Title": title.encode("utf-8").decode("latin-1", "replace"), "Tags": "test_tube", "Priority": "2"})
    if urllib.parse.urlsplit(url).hostname == urllib.parse.urlsplit(host).hostname:
        token, user, password = cfg.default("default-token"), cfg.default("default-user"), cfg.default("default-password")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        elif user:
            req.add_header("Authorization", "Basic " + base64.b64encode((user + ":" + password).encode()).decode())
    with urllib.request.urlopen(req, timeout=10) as r:
        r.read(4096)


def setup():
    cfg = Config()
    if not os.path.exists(cfg.path):
        cfg.lines = ["default-host: https://ntfy.sh", "default-command: '%s'" % DEFAULT_COMMAND, "subscribe:"]
        cfg.save()
    unit = os.path.expanduser("~/.config/systemd/user/" + UNIT)
    if service_state() == "missing":
        os.makedirs(os.path.dirname(unit), exist_ok=True)
        with open(unit, "w", encoding="utf-8") as f:
            f.write(UNIT_TEXT)
        systemctl("daemon-reload")
    systemctl("enable", "--now", UNIT)


def main(argv):
    cmd, args = (argv[0], argv[1:]) if argv else ("status", [])
    cfg, error = Config(), ""
    try:
        if cmd in ("enable", "disable", "add", "remove"):
            topic = args[0]
            if cmd == "add":
                cfg.add(topic)
            elif cmd == "remove":
                cfg.remove(topic)
            else:
                cfg.set_enabled(topic, cmd == "enable")
            cfg.save()
            restart_if_running()
        elif cmd in ("pause", "resume"):
            systemctl("stop" if cmd == "pause" else "start", UNIT)
        elif cmd == "test":
            publish(cfg, args[0], args[1] if len(args) > 1 else "ntfy", args[2] if len(args) > 2 else "Test")
        elif cmd == "setup":
            setup()
            cfg = Config()
        elif cmd != "status":
            raise SystemExit("unknown command: " + cmd)
    except (SystemExit, OSError, IndexError) as e:
        error = str(e) or "error"
    print(json.dumps(status(cfg, error)))


if __name__ == "__main__":
    main(sys.argv[1:])
