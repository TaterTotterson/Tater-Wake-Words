import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import github_api


ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "repos/TaterTotterson/Tater-Wake-Words/issues/454"


def result(code=0, *, body=None, error=""):
    return subprocess.CompletedProcess(["gh", "api", ENDPOINT], code,
                                       json.dumps(body) if body is not None else "", error)


class GitHubAPITests(unittest.TestCase):
    def test_timeout_retries_then_returns_only_complete_json(self):
        values = [result(1, error="gh: timed out (HTTP 504)"), result(1, error="gh: HTTP 502"), result(body={"number": 454})]
        with patch.object(github_api.subprocess, "run", side_effect=values) as run, \
                patch.object(github_api.time, "sleep") as sleep, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(github_api.read_json(ENDPOINT), {"number": 454})
        self.assertEqual(run.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [2, 4])
        self.assertEqual(run.call_args.kwargs["timeout"], 60)

    def test_persistent_outage_is_bounded_and_returns_deferred_status(self):
        with patch.object(github_api.subprocess, "run", return_value=result(1, error="gh: HTTP 504")) as run, \
                patch.object(github_api.time, "sleep") as sleep, patch.object(sys, "argv", ["helper", ENDPOINT]), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(github_api.main(), 75)
        self.assertEqual(run.call_count, 4)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [2, 4, 8])
        self.assertEqual(output.getvalue(), "")

    def test_rate_limits_network_errors_and_server_errors_are_retryable(self):
        for message in ("HTTP 408", "HTTP 429", "HTTP 500", "HTTP 503", "HTTP 504",
                        "rate limit exceeded (HTTP 403)", "secondary rate limit (HTTP 403)",
                        "dial tcp: no such host", "connection reset by peer", "TLS handshake timeout", "unexpected EOF"):
            with self.subTest(message=message):
                self.assertTrue(github_api.failure_details(message)[0])
        for message in ("HTTP 401", "Resource not accessible (HTTP 403)", "HTTP 404", "unknown command"):
            with self.subTest(message=message):
                self.assertFalse(github_api.failure_details(message)[0])

    def test_missing_access_does_not_retry_or_expose_response_secrets(self):
        output = io.StringIO()
        with patch.object(github_api.subprocess, "run", return_value=result(1, error="HTTP 403 Authorization: Bearer fake-private-value")) as run, \
                patch.object(github_api.time, "sleep") as sleep, contextlib.redirect_stderr(output):
            with self.assertRaisesRegex(github_api.GitHubUnavailable, "HTTP 403") as error:
                github_api.read_json(ENDPOINT)
        run.assert_called_once()
        sleep.assert_not_called()
        self.assertNotIn("fake-private-value", str(error.exception) + output.getvalue())

    def test_subprocess_timeout_and_invalid_json_retry(self):
        for failed in (subprocess.TimeoutExpired("gh", 60), result()):
            with self.subTest(failed=type(failed).__name__), \
                    patch.object(github_api.subprocess, "run", side_effect=[failed, result(body={"number": 454})]), \
                    patch.object(github_api.time, "sleep") as sleep, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(github_api.read_json(ENDPOINT), {"number": 454})
                sleep.assert_called_once_with(2)

    def test_cancellation_never_retries(self):
        for code, expected in ((-15, 143), (130, 130), (143, 143)):
            with self.subTest(code=code), patch.object(github_api.subprocess, "run", return_value=result(code)) as run, \
                    patch.object(github_api.time, "sleep") as sleep:
                with self.assertRaises(SystemExit) as error:
                    github_api.read_json(ENDPOINT)
                self.assertEqual(error.exception.code, expected)
                run.assert_called_once()
                sleep.assert_not_called()


class RunnerGitHubRecoveryTests(unittest.TestCase):
    def run_fixture(self, responses, *, git_failure=None):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / "scripts").mkdir()
        (root / "bin").mkdir()
        (root / "trainer").mkdir()
        for filename in ("train_issue_wake_word.sh", "github_api.py", "parse_wake_word_request.py"):
            shutil.copy2(ROOT / "scripts" / filename, root / "scripts" / filename)
        (root / "event.json").write_text('{"issue":{"number":454}}')
        (root / "responses.json").write_text(json.dumps(responses))
        # Keep backoff deterministic/instant only inside the test subprocesses.
        python = root / "bin/python3"
        python.write_text(f"#!{sys.executable}\nimport runpy,sys,time\ntime.sleep=lambda _:None\nsys.argv=sys.argv[1:]\nrunpy.run_path(sys.argv[0],run_name='__main__')\n")
        python.chmod(0o755)
        gh = root / "bin/gh"
        gh.write_text(f"#!{sys.executable}\n" + '''import json,os,sys
from pathlib import Path
root=Path(os.environ['TEST_ROOT'])
args=sys.argv[1:]
calls=root/'gh-calls.jsonl'
previous=[json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []
with calls.open('a') as stream: stream.write(json.dumps(args)+'\\n')
if args[:1]==['api']:
    choices=json.loads((root/'responses.json').read_text())
    count=sum(item[:1]==['api'] for item in previous)
    response=choices[min(count,len(choices)-1)]
    if 'body' in response: print(json.dumps(response['body']))
    if response.get('error'): print(response['error'],file=sys.stderr)
    raise SystemExit(response.get('code',0))
''')
        gh.chmod(0o755)
        trainer = root / "trainer/train_microwakeword_macos.sh"
        trainer.write_text('#!/bin/sh\ntouch "$TEST_ROOT/training-started"\nexit 0\n')
        trainer.chmod(0o755)
        if git_failure:
            git = root / "bin/git"
            fetch_status = 1 if git_failure == "fetch" else 0
            git.write_text('#!/bin/sh\ncase "$*" in\n*remote*) echo https://example.invalid/trainer; exit 0;;\n'
                           f'*fetch*) exit {fetch_status};;\n'
                           '*merge*) exit 1;;\n*) exit 1;;\nesac\n')
            git.chmod(0o755)
        env = {**os.environ, "PATH": str(root / "bin") + os.pathsep + os.environ["PATH"],
               "TEST_ROOT": str(root), "GITHUB_EVENT_PATH": str(root / "event.json"),
               "GITHUB_REPOSITORY": "TaterTotterson/Tater-Wake-Words", "WAKE_WORD_ISSUE_NUMBER": "454",
               "TATER_WAKE_EXTERNAL_ROOT": str(root), "TATER_WAKE_TRAINER_DIR": str(root / "trainer"),
               "TATER_WAKE_TMP_ROOT": str(root / "cache"), "RUNNER_TEMP": str(root / "tmp")}
        env.pop("MW_JOB_LOG", None)
        completed = subprocess.run(["/bin/bash", "scripts/train_issue_wake_word.sh"], cwd=root,
                                   env=env, text=True, capture_output=True, timeout=15)
        calls = [json.loads(line) for line in (root / "gh-calls.jsonl").read_text().splitlines()]
        return root, completed, calls

    def assert_not_failed_or_trained(self, root, calls):
        self.assertFalse((root / "training-started").exists())
        self.assertFalse(any(call[:2] == ["issue", "comment"] for call in calls))
        self.assertFalse(any(call[:2] == ["issue", "edit"] and "--add-label" in call and "mww-failed" in call for call in calls))

    def test_startup_recovers_from_504_and_respects_closed_request(self):
        root, completed, calls = self.run_fixture([
            {"code": 1, "error": "gh: HTTP 504"}, {"code": 1, "error": "gh: HTTP 503"},
            {"body": {"number": 454, "title": "mww: hey tater", "state": "closed"}},
        ])
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertEqual(sum(call[:1] == ["api"] for call in calls), 3)
        self.assert_not_failed_or_trained(root, calls)

    def test_startup_outage_leaves_word_queued_without_failed_comment_or_label(self):
        root, completed, calls = self.run_fixture([{"code": 1, "error": "gh: HTTP 504"}])
        self.assertEqual(completed.returncode, 75, completed.stdout + completed.stderr)
        self.assertIn("keeping issue #454 queued", completed.stdout)
        self.assertEqual(sum(call[:1] == ["api"] for call in calls), 4)
        self.assert_not_failed_or_trained(root, calls)
        self.assertFalse(list((root / "tmp").glob("tater-wake-event.*")))

    def test_outage_during_second_check_cannot_start_training_or_mark_failed(self):
        root, completed, calls = self.run_fixture([
            {"body": {"number": 454, "title": "mww: hey tater", "state": "open"}},
            {"code": 1, "error": "gh: HTTP 504"},
        ])
        self.assertEqual(completed.returncode, 75, completed.stdout + completed.stderr)
        self.assertEqual(sum(call[:1] == ["api"] for call in calls), 5)
        self.assert_not_failed_or_trained(root, calls)

    def test_access_failure_defers_without_repeated_authentication_attempts(self):
        root, completed, calls = self.run_fixture([{"code": 1, "error": "gh: HTTP 403"}])
        self.assertEqual(completed.returncode, 75, completed.stdout + completed.stderr)
        self.assertEqual(sum(call[:1] == ["api"] for call in calls), 1)
        self.assert_not_failed_or_trained(root, calls)

    def test_trainer_fetch_and_merge_failures_are_not_word_failures(self):
        for failure in ("fetch", "merge"):
            with self.subTest(failure=failure):
                root, completed, calls = self.run_fixture([
                    {"body": {"number": 454, "title": "mww: hey tater", "state": "open"}},
                ], git_failure=failure)
                self.assertEqual(completed.returncode, 75, completed.stdout + completed.stderr)
                self.assertIn("keeping issue #454 queued", completed.stdout)
                self.assert_not_failed_or_trained(root, calls)
                self.assertTrue((root / "trainer/train_microwakeword_macos.sh").is_file())

    def test_invalid_phrase_still_receives_its_normal_validation_failure(self):
        root, completed, calls = self.run_fixture([
            {"body": {"number": 454, "title": "mww: t", "state": "open"}},
        ])
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertFalse((root / "training-started").exists())
        self.assertTrue(any(call[:2] == ["issue", "edit"] and "--add-label" in call and "mww-failed" in call for call in calls))


if __name__ == "__main__":
    unittest.main()
