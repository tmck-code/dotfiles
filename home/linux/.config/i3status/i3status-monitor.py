#!/usr/bin/python3
"""Print the Samsung G85SB brightness and contrast for the i3status bar."""
import hashlib
import http.client
import json
import os
import ssl

CONFIG_PATH = os.path.join(
    os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
    "samsung-remote",
    "ipcontrol.json",
)
FALLBACK = "󰃟 ?  󰆕 ?"
PICTURE_STATE = os.path.join(
    os.path.expanduser("~"),
    ".cache",
    "samsung-remote",
    "picture.json",
)


def write_state(brightness, contrast):
    directory = os.path.dirname(PICTURE_STATE)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    temp_path = f"{PICTURE_STATE}.{os.getpid()}.tmp"
    fd = os.open(
        temp_path,
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
        0o600,
    )
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({"brightness": brightness, "contrast": contrast}, handle)
    os.replace(temp_path, PICTURE_STATE)


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port, context, expected_fingerprint):
        super().__init__(host, port, context=context, timeout=1.5)
        self.expected_fingerprint = expected_fingerprint
        self.fingerprint = None

    def connect(self):
        super().connect()
        cert = self.sock.getpeercert(binary_form=True)
        if not cert:
            raise RuntimeError("monitor did not present a TLS certificate")
        self.fingerprint = hashlib.sha256(cert).hexdigest()
        if (
            self.expected_fingerprint
            and self.fingerprint != self.expected_fingerprint
        ):
            self.close()
            raise RuntimeError("monitor TLS certificate fingerprint changed")


def rpc(connection, token, method):
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": "1",
            "method": method,
            "params": {"AccessToken": token},
        }
    )
    connection.request(
        "POST",
        "/",
        body,
        {
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    response = connection.getresponse()
    data = response.read().decode("utf-8", "replace")
    message = json.loads(data)
    if not isinstance(message, dict) or "result" not in message:
        raise RuntimeError(f"unexpected response: {data[:200]}")
    return message["result"]


def main():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as handle:
            config = json.load(handle)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        connection = PinnedHTTPSConnection(
            config["host"],
            int(config.get("port", 1516)),
            context,
            config.get("fingerprint"),
        )
        try:
            token = config["token"]
            backlight = rpc(connection, token, "backlightControl")["backlight"]
            contrast = rpc(connection, token, "contrastControl")["contrast"]
        finally:
            connection.close()
        brightness = int(backlight)
        contrast = int(contrast)
        try:
            write_state(brightness, contrast)
        except OSError:
            pass
        print(f"󰃟 {brightness}  󰆕 {contrast}")
    except Exception:
        try:
            write_state(None, None)
        except OSError:
            pass
        print(FALLBACK)


if __name__ == "__main__":
    main()
