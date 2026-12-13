import contextlib
import http.server
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "rsi" / "development_agent.py"
spec = importlib.util.spec_from_file_location("development_agent", SCRIPT)
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)


class ModelHandler(http.server.BaseHTTPRequestHandler):
    response = {}
    requests = 0

    def do_POST(self):
        type(self).requests += 1
        self.rfile.read(int(self.headers["Content-Length"]))
        payload = json.dumps({"response": json.dumps(type(self).response)}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_args):
        pass


class DevelopmentAgentTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.remote = self.root / "remote.git"
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.command(self.root, "git", "init", "--bare", str(self.remote))
        self.command(self.repo, "git", "init", "-b", "main")
        self.command(self.repo, "git", "config", "user.name", "Test")
        self.command(self.repo, "git", "config", "user.email", "test@example.invalid")
        self.command(self.repo, "git", "remote", "add", "origin", str(self.remote))
        for directory in ("agents", "continuity", "tests"):
            (self.repo / directory).mkdir()
        self.task = {
            "id": "test-1",
            "status": "approved",
            "title": "Update demo",
            "instructions": "Change VALUE to new.",
            "approval": {"by": "owner", "reference": "approved request"},
            "allowed_files": ["demo.py"],
            "context_files": ["tests/test_demo.py"],
            "checks": ["python-tests"],
        }
        self.write("agents/development_tasks.json", json.dumps([self.task]))
        self.write("continuity/OWNER_STONE.json", json.dumps({
            "autonomy_grant": {"status": "FULL_AUTONOMY_GRANTED_BY_VAUGHN"}
        }))
        self.write("demo.py", "VALUE = 'old'\n")
        self.write("tests/test_demo.py", (
            "import os\nimport unittest\nimport demo\n"
            "class DemoTest(unittest.TestCase):\n"
            " def test_value(self):\n"
            "  self.assertEqual(demo.VALUE, 'new')\n"
            "  self.assertNotIn('OLLAMA_TOKEN', os.environ)\n"
        ))
        self.command(self.repo, "git", "add", ".")
        self.command(self.repo, "git", "commit", "-m", "initial")
        self.command(self.repo, "git", "push", "-u", "origin", "main")
        self.base = self.command(self.repo, "git", "rev-parse", "HEAD")
        ModelHandler.response = {"files": [{"path": "demo.py", "content": "VALUE = 'new'\n"}]}
        ModelHandler.requests = 0
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), ModelHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
        self.endpoint = f"http://127.0.0.1:{self.server.server_port}"

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def write(self, name, content):
        (self.repo / name).write_text(content, encoding="utf-8")

    def command(self, cwd, *args):
        return subprocess.run(args, cwd=cwd, check=True, text=True, capture_output=True).stdout.strip()

    def publish(self, name, content):
        self.write(name, content)
        self.command(self.repo, "git", "add", name)
        self.command(self.repo, "git", "commit", "-m", "update fixture")
        self.command(self.repo, "git", "push")

    def remote_content(self, name):
        return self.command(self.root, "git", "--git-dir", str(self.remote), "show", f"main:{name}")

    def test_pulse_selects_and_pushes_one_verified_task(self):
        with mock.patch.dict(os.environ, {"OLLAMA_TOKEN": "secret-value"}):
            result = agent.run(self.repo, None, self.endpoint, "example-model", "secret-value", True)
        self.assertEqual(result["status"], "pushed")
        self.assertEqual(self.remote_content("demo.py"), "VALUE = 'new'")
        task = json.loads(self.remote_content("agents/development_tasks.json"))[0]
        self.assertEqual(task["status"], "completed")
        self.assertEqual(task["result"]["base_commit"], self.base)
        self.assertEqual(task["result"]["checks"], ["python-tests"])
        self.assertEqual(self.command(self.repo, "git", "rev-parse", "HEAD"), self.base)
        self.assertEqual(agent.run(self.repo, None, self.endpoint, "", None, True)["status"], "idle")
        self.assertEqual(ModelHandler.requests, 1)

    def test_failed_checks_do_not_publish_or_complete_task(self):
        ModelHandler.response = {"files": [{"path": "demo.py", "content": "VALUE = 'wrong'\n"}]}
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(agent.AgentError, "python-tests failed"):
                agent.run(self.repo, "test-1", self.endpoint, "example-model", None, True)
        self.assertEqual(self.remote_content("demo.py"), "VALUE = 'old'")
        self.assertEqual(json.loads(self.remote_content("agents/development_tasks.json"))[0]["status"], "approved")

    def test_rejects_unapproved_model_output(self):
        ModelHandler.response = {"files": [{"path": "other.py", "content": "pass\n"}]}
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(agent.AgentError, "unapproved"):
                agent.run(self.repo, "test-1", self.endpoint, "example-model", None, True)
        self.assertEqual(self.remote_content("demo.py"), "VALUE = 'old'")

    def test_paused_owner_grant_blocks_before_model_request(self):
        self.publish("continuity/OWNER_STONE.json", json.dumps({"autonomy_grant": {"status": "PAUSED"}}))
        with self.assertRaisesRegex(agent.AgentError, "not active"):
            agent.run(self.repo, "test-1", self.endpoint, "example-model", None, True)
        self.assertEqual(ModelHandler.requests, 0)

    def test_remote_advancing_rejects_push_without_force(self):
        original = agent.run_checks

        def advance_remote(root, checks):
            original(root, checks)
            self.write("another.py", "VALUE = 1\n")
            self.command(self.repo, "git", "add", "another.py")
            self.command(self.repo, "git", "commit", "-m", "concurrent update")
            self.command(self.repo, "git", "push")

        with mock.patch.object(agent, "run_checks", side_effect=advance_remote):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaisesRegex(agent.AgentError, "push failed"):
                    agent.run(self.repo, "test-1", self.endpoint, "example-model", None, True)
        self.assertEqual(self.remote_content("demo.py"), "VALUE = 'old'")
        self.assertEqual(json.loads(self.remote_content("agents/development_tasks.json"))[0]["status"], "approved")

    def test_no_push_prepares_a_commit_without_completing_remote_task(self):
        result = agent.run(self.repo, "test-1", self.endpoint, "example-model", None, False)
        self.assertEqual(result["status"], "prepared")
        self.assertEqual(self.remote_content("demo.py"), "VALUE = 'old'")
        self.assertEqual(
            self.command(Path(result["worktree"]), "git", "show", f"{result['commit']}:demo.py"),
            "VALUE = 'new'",
        )

    def test_path_and_endpoint_guards(self):
        for path in ("../escape", ".github/workflows/x.yml", "agents/development_tasks.json",
                     "rsi/development_agent.py", "rsi/cadence_dream_feed.py"):
            with self.subTest(path=path), self.assertRaises(agent.AgentError):
                agent.checked_path(path)
        with self.assertRaises(agent.AgentError):
            agent.model_endpoint("http://example.com:11434")
        with self.assertRaises(agent.AgentError):
            agent.model_endpoint("https://user:password@example.com")

    def test_node_check_fails_if_there_are_no_node_tests(self):
        with self.assertRaisesRegex(agent.AgentError, "requires at least one"):
            agent.run_checks(self.repo, ["node-tests"])


class DreamPulseHookTest(unittest.TestCase):
    def test_pulse_keeps_sync_and_triggers_agent_with_local_model(self):
        script = SCRIPT.parent / "cadence_dream_feed.py"
        dream_spec = importlib.util.spec_from_file_location("cadence_dream_feed", script)
        dream = importlib.util.module_from_spec(dream_spec)
        dream_spec.loader.exec_module(dream)
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(dream, "SB", directory), \
                 mock.patch.object(dream, "RSI", str(Path(directory) / "rsi")), \
                 mock.patch.object(dream, "load_roster", return_value={}), \
                 mock.patch.object(dream, "list_installed_ollama_models", return_value=["phi3:latest"]), \
                 mock.patch.object(dream, "ollama_generate", return_value=("a dream", "phi3:latest", 2)), \
                 mock.patch.object(dream, "post_json", return_value=("200", {})) as post, \
                 mock.patch.object(dream.subprocess, "run", return_value=subprocess.CompletedProcess(
                     [], 0, json.dumps({"status": "pushed", "task": "test-1",
                                       "commit": "abc123", "checks": ["python-tests"]})
                 )) as run, \
                 mock.patch.dict(os.environ, {}, clear=True), \
                 contextlib.redirect_stdout(io.StringIO()):
                dream.main()
            self.assertEqual(post.call_count, 4)
            self.assertEqual(post.call_args.args[1]["source_app"], "cadence-development-agent")
            self.assertEqual(run.call_args.args[0][-1], "--next")
            self.assertEqual(run.call_args.kwargs["env"]["OLLAMA_MODEL"], "phi3:latest")
            entry = json.loads((Path(directory) / "rsi" / "dream_feed.jsonl").read_text())
            self.assertEqual(entry["dream_status"], "silver")
            self.assertFalse(entry["vaughn_verified"])

    def test_model_failure_does_not_fabricate_a_verified_dream(self):
        script = SCRIPT.parent / "cadence_dream_feed.py"
        dream_spec = importlib.util.spec_from_file_location("cadence_dream_feed_failure", script)
        dream = importlib.util.module_from_spec(dream_spec)
        dream_spec.loader.exec_module(dream)
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(dream, "SB", directory), \
                 mock.patch.object(dream, "RSI", str(Path(directory) / "rsi")), \
                 mock.patch.object(dream, "load_roster", return_value={}), \
                 mock.patch.object(dream, "list_installed_ollama_models", return_value=[]), \
                 mock.patch.object(dream, "ollama_generate", return_value=("", "phi3:latest", 0)), \
                 mock.patch.object(dream, "post_json", return_value=("000", {})), \
                 mock.patch.object(dream.subprocess, "run", return_value=subprocess.CompletedProcess(
                     [], 0, json.dumps({"status": "idle"})
                 )), \
                 mock.patch.dict(os.environ, {}, clear=True), \
                 contextlib.redirect_stdout(io.StringIO()):
                dream.main()
            entry = json.loads((Path(directory) / "rsi" / "dream_feed.jsonl").read_text())
            self.assertEqual(entry["dream_status"], "model_unavailable")
            self.assertFalse(entry["vaughn_verified"])
            self.assertEqual(entry["tokens"], 0)
            self.assertIn("No model output", entry["dream"])


if __name__ == "__main__":
    unittest.main()
