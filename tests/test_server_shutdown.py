import http.client
import queue
import re
import socket
import subprocess
import sys
import tempfile
import unittest

from contextlib import closing
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode

import database


class TestServerShutdown(unittest.TestCase):

    def test_real_waitress_exit_releases_port(self):

        with tempfile.TemporaryDirectory() as directory:

            root = Path(directory)

            db = root / "data" / "test.db"
            settings = root / "settings.json"

            script = (
                "import sys; from app import create_app; "
                "from server_runner import run_server; "
                "run_server(create_app(db_path=sys.argv[1], "
                "settings_path=sys.argv[2]), port=0)"
            )

            process = subprocess.Popen(
                [
                    sys.executable,
                    "-u",
                    "-c",
                    script,
                    str(db),
                    str(settings)
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace"
            )

            lines = queue.Queue()

            def read_output():

                for line in process.stdout:
                    lines.put(line)

                lines.put(None)

            reader = Thread(
                target=read_output,
                daemon=True
            )

            reader.start()

            try:

                for _ in range(20):

                    line = lines.get(timeout=10)

                    self.assertIsNotNone(
                        line,
                        "Server exited during startup"
                    )

                    match = re.search(
                        r"MBA CET Tracker: http://127\.0\.0\.1:(\d+)",
                        line
                    )

                    if match:
                        port = int(match.group(1))
                        break

                else:
                    self.fail(
                        "Server did not report "
                        "its listening port"
                    )

                def send(
                    method,
                    path,
                    data=None,
                    headers=None
                ):
                    with closing(
                        http.client.HTTPConnection(
                            "127.0.0.1",
                            port,
                            timeout=10
                        )
                    ) as conn:

                        conn.request(
                            method,
                            path,
                            body=data,
                            headers=headers or {}
                        )

                        response = conn.getresponse()

                        return (
                            response.status,
                            response.getheaders(),
                            response.read().decode("utf-8")
                        )

                status, headers, html = send(
                    "GET",
                    "/settings"
                )

                self.assertEqual(status, 200)

                cookie = next(
                    value.split(";", 1)[0]
                    for key, value in headers
                    if key.lower() == "set-cookie"
                )

                token = re.search(
                    r'name="csrf_token"\s+value="([^"]+)"',
                    html
                ).group(1)

                before = db.read_bytes()

                status, _, html = send(
                    "POST",
                    "/settings/shutdown",
                    urlencode({
                        "csrf_token": token,
                        "confirm_exit": "yes"
                    }),
                    {
                        "Cookie": cookie,
                        "Content-Type": (
                            "application/x-www-form-urlencoded"
                        ),
                        "Origin": (
                            f"http://127.0.0.1:{port}"
                        )
                    }
                )

                self.assertEqual(status, 200)

                self.assertIn(
                    "Shutdown requested",
                    html
                )

                self.assertEqual(
                    process.wait(timeout=10),
                    0
                )

                with self.assertRaises(OSError):

                    with socket.create_connection(
                        ("127.0.0.1", port),
                        timeout=1
                    ):
                        pass

                self.assertEqual(
                    db.read_bytes(),
                    before
                )

                with closing(
                    database.connect_db(
                        db,
                        read_only=True
                    )
                ) as conn:

                    self.assertEqual(
                        conn.execute(
                            "PRAGMA integrity_check"
                        ).fetchone()[0],
                        "ok"
                    )

                    self.assertEqual(
                        conn.execute(
                            "PRAGMA foreign_key_check"
                        ).fetchall(),
                        []
                    )

            finally:

                # Terminate only the disposable test
                # process if this test fails.
                if process.poll() is None:

                    process.terminate()

                    process.wait(timeout=10)

                reader.join(timeout=2)

                process.stdout.close()