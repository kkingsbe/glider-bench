# Security

## Report a vulnerability

Use [GitHub private vulnerability reporting](https://github.com/kkingsbe/glider-bench/security/advisories/new)
when available. If the form is unavailable, open a public issue asking for a private
contact channel and leave out the vulnerability details. Send the affected version or
commit, operating system, deployment method, impact and a minimal reproduction privately.
Replace all keys, hostnames, private winds and real transcripts with synthetic examples.

## Who can use Mission Control

Mission Control is a single-user operator console. It has **no authentication**.
Anyone who can reach it can inspect runs, control the queue, edit endpoint profiles
and use configured providers at your expense. Host and Origin checks help with
browser requests. They do not identify the caller.

- Use the default `127.0.0.1` binding. To reach a remote machine, prefer an SSH port
  forward such as `ssh -L 8770:127.0.0.1:8770 user@host`.
- For a trusted LAN, `gliderbench ui --host 0.0.0.0` or
  `GLIDERBENCH_BIND=0.0.0.0` in Compose publishes on all interfaces. Restrict the
  port to authorized machines with a firewall. The built-in server uses plain HTTP.
- For a reverse proxy, require authentication and HTTPS before forwarding traffic.
  `GLIDERBENCH_PUBLIC_URL` allows the configured origin through the request guard.
  It provides no access control. For the optional Cloudflare Tunnel, protect the
  hostname with an access policy, configure the route to `http://app:8770`, set
  `GLIDERBENCH_PUBLIC_URL` and `CLOUDFLARE_TUNNEL_TOKEN` in `.env`, then run
  `docker compose --profile tunnel up -d`. Keep the host port on loopback.

## Running model-generated code

Use `--no-python` if the agent only needs the flight tools and telemetry.
For Python analysis, explicitly choose `--python-sandbox docker`. The CLI default
`auto` can fall back to the local `jail` interpreter. Use that interpreter only for
trusted development. Its Python audit hook cannot provide a hard isolation boundary.

Compose mounts the Docker socket in the app so it can launch analysis containers.
Control of a rootful [Docker daemon](https://docs.docker.com/engine/security/) can
grant control of its host. Treat the app, image sources and anyone with console access
as trusted. The analysis container gets a writable workspace and has networking
disabled. Use a dedicated disposable host for untrusted workloads. Open generated
HTML only from a source you trust.

## What to keep private

| Material | Default locations |
| --- | --- |
| API keys in plaintext, endpoint URLs and presets | `.gliderbench/` or `data/home/` in Compose |
| Private winds and evaluation caches | `.evaluator/` or `data/evaluator/` in Compose |
| Model messages, tool calls, telemetry and scorecards | `agent_runs/`, `sweep_runs/`, `eval_out/` and `data/runs/` |
| Local configuration and tunnel token | `.env` |

Restrict these paths and their backups to the evaluator account, including custom
locations. A private evaluation's scorecards and replays can reveal wind parameters.
Share reviewed aggregates and fingerprints. Never upload a complete data directory,
raw run or rendered Compose configuration to an issue.

Verify the model URL before supplying credentials. The CLI reads `OPENAI_API_KEY`
even for a local endpoint. A saved endpoint retains its key when you edit the URL
and leave the key field blank. Clear the key or create a new profile when switching
providers. Model requests send prompts, designs and tool output to that provider.
The UI and brochure request Google Fonts. Standalone HTML replays load Three.js
from a CDN.

If a credential is committed, revoke or rotate it immediately. Removing a file in a
later commit leaves earlier copies in history. Review all branches, tags, artifacts
and forks before publishing. See [GitHub's sensitive-data guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository).
