# Approved development agent

The Cadence pulse runs the existing dream and Base44 sync, then checks
`agents/development_tasks.json` on `origin/main`. It selects the first approved task,
at most one per invocation. It does not interpret dreams or the older
`agents/task_queue.json` as authorization. The existing oscillator, mirror, backup,
and push steps remain in the external pulse launcher.
New dream records are marked unverified (`silver`), or `model_unavailable` when
neither model source responds; they are not evidence of completed development.
After a successful development push, the pulse posts the task ID, commit SHA and
passed checks to both existing Base44 endpoints. Failed delivery is logged explicitly;
an HTTP 200 response does not establish that a receiving agent executed anything.

The agent fetches `main`, checks that `continuity/OWNER_STONE.json` grants autonomy,
asks an Ollama-compatible model for complete replacements of explicitly allowed files,
and runs the selected checks. Only if the checks pass does it commit the changes and
the completed queue entry together and push to `main`. It never force-pushes. A
concurrent update causes a push failure; the task remains approved on the remote.
If a model or check fails, the task also remains approved and the next pulse will
retry it. The pulse logs the failure but continues its existing work.

The original pulse launcher is on the Mac, outside this repository. Its repository
checkout must pull this version and run `rsi/cadence_dream_feed.py` for the hook to
take effect. The backed-up launcher pulls/rebases the RSI repository at the end of a
tick. Confirm the live launcher and its logs on the host; installing these files in
GitHub alone does not establish that the host received or ran them.

## Approve a task

Commit an entry to `agents/development_tasks.json` on `main`, for example:

```json
[
  {
    "id": "fix-example",
    "status": "approved",
    "title": "Fix the example",
    "instructions": "Describe the precise change and acceptance criteria.",
    "approval": {
      "by": "owner",
      "reference": "Link or description of the owner's approval"
    },
    "allowed_files": ["example.py", "tests/test_example.py"],
    "context_files": ["README.md"],
    "checks": ["python-tests"]
  }
]
```

`allowed_files` are exact paths, not globs; new UTF-8 files are allowed. Context files
are read-only. Add task-specific tests to the allowed files when appropriate. Supported
checks are `python-tests` (`python3 -m unittest discover -s tests`) and `node-tests`
(`node --test` over `tests/**/*.test.{js,mjs,cjs}`). At least one check is required;
Node checks fail when no matching test exists. Checks demonstrate only what the tests
actually cover, not that every acceptance criterion is met.

The queue, owner state, agent implementation, pulse entry point, generated pulse data,
GitHub configuration, and the agent's own tests cannot be edited by the model.
Review paths and context carefully: the model receives the full contents of the
specified files. The approval fields are an auditable convention, **not a verified
signature**: anyone who can write to the queue can assert approval.

## Models and running

On the existing Mac pulse, configure `OLLAMA_MODEL` to an installed coding model.
If unset, the pulse uses its chosen locally installed specialist model. `OLLAMA_URL`
defaults to `http://127.0.0.1:11434`; remote endpoints must use HTTPS. Optional
`OLLAMA_TOKEN` is sent as a bearer token. Set these in the launcher environment, never
in a committed file. If no model is available when a task is approved, the task fails
explicitly and remains approved. The Base44 dream fallback is not a development model.

From any checkout with Python 3, Git, an Ollama endpoint and push credentials:

```sh
export OLLAMA_MODEL='your-installed-coding-model'
python3 rsi/development_agent.py --task fix-example
# Or select the first approved task:
python3 rsi/development_agent.py --next
```

Use `--no-push` to prepare a commit without publishing it; the queue on `main` remains
unchanged. Worktrees are retained under the repository's Git common directory in
`development-agent/`, including failed proposals, for inspection. Configure Git
credentials for `origin`; do not store credentials in the repository.

For GitHub Actions, configure the repository variable `OLLAMA_MODEL` and secrets
`OLLAMA_URL` and, if needed, `OLLAMA_TOKEN`. Dispatch **Run approved development
task** with the task ID. A GitHub-hosted runner cannot reach an Ollama server on your
Mac's loopback interface: provide a securely accessible HTTPS endpoint, or adapt the
workflow to a trusted self-hosted runner. The workflow is manual; the existing Mac
pulse provides the automatic cadence.

## Safety and scope

The model is not given arbitrary commands, but generated code **is executed by the
test runner**. Path restrictions, stripped environment variables and tests are not
an operating-system sandbox. Use an isolated, low-privilege machine and restrict its
filesystem, credentials and network. Review the risk of automated direct-to-main
commits, particularly in a public repository. A test can pass while functionality,
security or requirements are still wrong.

The existing Git-based pulse uses concurrent commits and has its own rebase conflict
handling. This agent protects the pulse's generated files and rejects non-fast-forward
pushes, but cannot control that external launcher's conflict strategy. Inspect both
the development result and pulse log after enabling it. This agent does not deploy,
change other repositories, or report its results as verified by a person.
