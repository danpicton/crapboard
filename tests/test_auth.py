import re
import os
import subprocess
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode
from unittest.mock import patch

from crapboard.auth import BrowserAuth, SESSION_SECONDS
from crapboard.service import Crapboard
from crapboard.web import main, make_handler


HOME = "https://home.example.test"
MESH = "https://mesh.example.test"
PASSPHRASE = "a memorable private passphrase"


class BrowserAuthTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.secret = Path(self.directory.name) / "secret"
        self.secret.write_text(PASSPHRASE + "\n", encoding="utf-8")
        self.now = [1_700_000_000]
        self.service = Crapboard(self.directory.name)
        self.auth = self.new_auth()

    def new_auth(self):
        return BrowserAuth(self.directory.name, self.secret, [HOME, MESH],
                           clock=lambda: self.now[0])

    def request(self, method, path, fields=None, *, host="home.example.test", cookie="",
                origin=None, auth=None):
        body = urlencode(fields or {}).encode()
        handler = object.__new__(make_handler(self.service, auth or self.auth))
        handler.path = path
        handler.headers = {"Host": host, "Content-Length": str(len(body)), "Cookie": cookie}
        if origin is not None:
            handler.headers["Origin"] = origin
        handler.rfile = BytesIO(body)
        handler.wfile = BytesIO()
        response = {"headers": {}}
        handler.send_response = lambda status: response.update(status=status)
        handler.send_header = lambda name, value: response["headers"].update({name: value})
        handler.end_headers = lambda: None
        getattr(handler, f"do_{method}")()
        response["body"] = handler.wfile.getvalue().decode()
        return response

    def sign_in(self, *, host="home.example.test", origin=HOME, auth=None):
        response = self.request("POST", "/sign-in", {"passphrase": PASSPHRASE},
                                host=host, origin=origin, auth=auth)
        self.assertEqual(response["status"], 303)
        return response["headers"]["Set-Cookie"].split(";", 1)[0]

    def test_protected_content_requires_sign_in_and_csrf(self):
        board = self.service.create_board("Home")
        self.assertEqual(self.request("GET", "/")["headers"]["Location"], "/sign-in")
        self.assertEqual(self.request("POST", "/boards", {"name": "Wrong"})["status"], 303)
        self.assertEqual(len(self.service.list_boards()), 1)

        cookie = self.sign_in()
        page = self.request("GET", "/", cookie=cookie)
        self.assertEqual(page["status"], 200)
        self.assertIn("Home", page["body"])
        self.assertIn("Sign out", page["body"])
        csrf = re.search(r'name="_csrf" value="([^"]+)"', page["body"]).group(1)
        self.assertEqual(self.request("POST", "/boards", {"name": "Wrong"},
                                      cookie=cookie, origin=HOME)["status"], 403)
        self.assertEqual(self.request("POST", "/boards", {"name": "Wrong", "_csrf": "bad"},
                                      cookie=cookie, origin=HOME)["status"], 403)
        self.assertEqual(self.request("POST", "/boards", {"name": "Wrong", "_csrf": csrf},
                                      cookie=cookie, origin=MESH)["status"], 403)
        result = self.request("POST", "/boards", {"name": "New", "_csrf": csrf},
                              cookie=cookie, origin=HOME)
        self.assertEqual(result["status"], 303)
        self.assertEqual({item["name"] for item in self.service.list_boards()}, {"Home", "New"})

    def test_sessions_are_host_bound_persist_and_expire(self):
        cookie = self.sign_in()
        cookie_header = self.request(
            "POST", "/sign-in", {"passphrase": PASSPHRASE}, origin=HOME
        )["headers"]["Set-Cookie"]
        self.assertIn("Secure; HttpOnly; SameSite=Lax", cookie_header)
        self.assertNotIn("Domain=", cookie_header)
        self.assertEqual(self.request("GET", "/", host="mesh.example.test",
                                      cookie=cookie)["status"], 303)
        mesh_cookie = self.sign_in(host="mesh.example.test", origin=MESH)
        self.assertEqual(self.request("GET", "/", host="mesh.example.test",
                                      cookie=mesh_cookie)["status"], 200)
        restarted = self.new_auth()
        self.assertEqual(self.request("GET", "/", cookie=cookie, auth=restarted)["status"], 200)
        self.now[0] += SESSION_SECONDS
        self.assertEqual(self.request("GET", "/", cookie=cookie, auth=restarted)["status"], 303)

    def test_sign_out_and_passphrase_rotation_revoke_sessions(self):
        cookie = self.sign_in()
        page = self.request("GET", "/", cookie=cookie)["body"]
        csrf = re.search(r'name="_csrf" value="([^"]+)"', page).group(1)
        response = self.request("POST", "/sign-out", {"_csrf": csrf},
                                cookie=cookie, origin=HOME)
        self.assertEqual(response["status"], 303)
        self.assertIn("Max-Age=0", response["headers"]["Set-Cookie"])
        self.assertEqual(self.request("GET", "/", cookie=cookie)["status"], 303)

        other = self.sign_in()
        self.secret.write_text("another memorable passphrase\n", encoding="utf-8")
        restarted = self.new_auth()
        self.assertEqual(self.request("GET", "/", cookie=other, auth=restarted)["status"], 303)

    def test_bad_hosts_cross_origin_login_and_throttling_are_rejected(self):
        self.assertEqual(self.request("GET", "/sign-in", host="other.example.test")["status"], 421)
        self.assertEqual(self.request("POST", "/sign-in", {"passphrase": PASSPHRASE},
                                      origin=MESH)["status"], 403)
        for _ in range(3):
            rejected = self.request("POST", "/sign-in", {"passphrase": "incorrect"},
                                    origin=HOME)
            self.assertEqual(rejected["status"], 401)
            self.assertIn('name="passphrase"', rejected["body"])
        throttled = self.request("POST", "/sign-in", {"passphrase": PASSPHRASE}, origin=HOME)
        self.assertEqual(throttled["status"], 429)
        self.assertIn('name="passphrase"', throttled["body"])
        self.now[0] += 2
        self.sign_in()

    def test_plain_http_and_origin_paths_are_not_allowed(self):
        for origin in ("http://home.example.test", "https://home.example.test/path"):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                BrowserAuth(self.directory.name, self.secret, [origin])

    def test_configured_hostnames_are_case_insensitive(self):
        auth = BrowserAuth(self.directory.name, self.secret,
                           ["https://HOME.EXAMPLE.TEST", MESH], clock=lambda: self.now[0])
        self.assertEqual(auth.origin_for_host("home.example.test"), HOME)


class NetworkStartupTests(unittest.TestCase):
    def test_network_listener_requires_secret_and_allowed_origin(self):
        with tempfile.TemporaryDirectory() as directory:
            secret = Path(directory) / "secret"
            secret.write_text(PASSPHRASE, encoding="utf-8")
            for extra in ([], ["--auth-secret-file", str(secret)]):
                with self.subTest(extra=extra), \
                        patch.dict(os.environ, {}, clear=True), \
                        patch("sys.argv", ["crapboard.web", "--data-dir", directory,
                                           "--host", "0.0.0.0", *extra]), \
                        patch("sys.stderr"):
                    with self.assertRaises(SystemExit) as error:
                        main()
                    self.assertEqual(error.exception.code, 2)

    def test_network_listener_accepts_two_https_origins(self):
        with tempfile.TemporaryDirectory() as directory:
            secret = Path(directory) / "secret"
            secret.write_text(PASSPHRASE, encoding="utf-8")
            arguments = ["crapboard.web", "--data-dir", directory, "--host", "0.0.0.0",
                         "--auth-secret-file", str(secret), "--allowed-origin", HOME,
                         "--allowed-origin", MESH]
            with patch.dict(os.environ, {}, clear=True), patch("sys.argv", arguments), \
                    patch("crapboard.web.ThreadingHTTPServer") as server, patch("builtins.print"):
                main()
            self.assertEqual(server.call_args.args[0], ("0.0.0.0", 8000))


class ConcurrentWriterTests(unittest.TestCase):
    def test_separate_processes_cannot_both_save_a_stale_record(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Crapboard(directory)
            board = service.create_board("Home")
            task = service.create_task(board["id"], "First")
            version = service.record_version("tasks", task["id"])
            script = ("import sys\n"
                      "from crapboard.service import Crapboard, ConflictError\n"
                      "service = Crapboard(sys.argv[1])\n"
                      "print('ready', flush=True)\n"
                      "sys.stdin.readline()\n"
                      "try:\n"
                      "    service.update_task(sys.argv[2], title=sys.argv[4], "
                      "expected_version=sys.argv[3])\n"
                      "    print('saved', flush=True)\n"
                      "except ConflictError:\n"
                      "    print('conflict', flush=True)\n")
            processes = [subprocess.Popen(
                [sys.executable, "-c", script, directory, task["id"], version, title],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            ) for title in ("From browser", "From MCP")]
            for process in processes:
                self.assertEqual(process.stdout.readline().strip(), "ready")
            for process in processes:
                process.stdin.write("go\n")
                process.stdin.flush()
            outcomes = [process.stdout.readline().strip() for process in processes]
            for process in processes:
                _, errors = process.communicate(timeout=10)
                self.assertEqual(process.returncode, 0, errors)
            self.assertEqual(sorted(outcomes), ["conflict", "saved"])
            self.assertIn(service.get_task(task["id"])["title"], ("From browser", "From MCP"))
