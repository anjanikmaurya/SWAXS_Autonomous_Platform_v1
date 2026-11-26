# AI token handling

**What this is for.** Setting up the token the Guinier AI assistant (port 5109)
needs, and keeping it safe. Every other optional AI feature uses the same login:
the Autonomous Analyser's AI fitter, AI Advisor / Co-pilot / Pilot, knowledge
drafting and loop advice (all through `src/ai/models.py`), the Quality Gate's LLM
check and the AI stall reading in Autonomous Watch. Everything else in the
platform works without a token.

The AI features reach **SLAC-managed AI services** through the enterprise gateway
(SLAC IT KB0015379). The token is a privileged credential: treat it like a
password. **Never** put it in chat, email, tickets, scripts, `.env` or version
control.

## What you need

| Item | Value / source | Secret? |
|---|---|---|
| Endpoint | `https://ai-api.slac.stanford.edu` | No |
| Auth | `ANTHROPIC_AUTH_TOKEN` (Bearer) — your SLAC API token | **Yes** |
| Model | `us.anthropic.claude-sonnet-4-6` (gateway/Bedrock id; the default) | No |
| Network | SLAC onsite **or** SLAC VPN (gateway is unreachable offsite) | — |

Request a token via ServiceNow:
<https://slacprod.servicenowservices.com/it_services?id=sc_cat_item&sys_id=515f28711b607110c5d320eae54bcb64>

## How this project consumes it

`src/ai/assistant.py`, and `src/ai/models.py` for every other AI caller, read
everything from the **environment** (never the repo):

- `ANTHROPIC_AUTH_TOKEN` → Bearer auth (preferred, SLAC gateway)
- `ANTHROPIC_BASE_URL`   → gateway endpoint
- `ANTHROPIC_MODEL`      → gateway model id
- `ANTHROPIC_API_KEY`    → only a fallback for the direct Anthropic API

If those aren't already set in the environment, the app automatically loads them
from **`~/.claude/settings.json`** (the same file the Claude Code CLI uses) — so
you configure the token in **one place** and both tools share it. Real
environment variables always take precedence; the doc placeholder token is
ignored.

The gateway only accepts its own model ids (`us.anthropic.…`); a bare id such as
`claude-sonnet-5` is rejected. The default model is, in order: an app-specific
variable (e.g. `SWAXS_DESIGN_MODEL`), `ANTHROPIC_MODEL`, the settings file's
`ANTHROPIC_DEFAULT_SONNET_MODEL`, then `us.anthropic.claude-sonnet-4-6`. The
Analyser lets you pick another model and test the connection; from a terminal,
`python tools/ai_check.py` makes one tiny real call and prints no secret.

Off SLAC only, `src/ai/models.py` also reads `ANTHROPIC_API_KEY` (direct
Anthropic API) from the project's `.env` as a last fallback. The SLAC token never
goes there.

## Recommended setup — single source: `~/.claude/settings.json`

This is the SLAC-sanctioned location (KB0015379), shared with the Claude Code CLI.
Configure the token once here and the SWAXS app uses it too.

1. Create the directory and file (use a text editor so the token never lands in
   your shell history):
   ```bash
   mkdir -p ~/.claude && chmod 700 ~/.claude
   nano ~/.claude/settings.json      # or TextEdit / VS Code
   ```
2. Paste the JSON block from KB0015379, replacing `yourSlacApiKeyHere` with your
   issued SLAC token. The `env` block must include at least:
   ```json
   {
     "env": {
       "ANTHROPIC_BASE_URL": "https://ai-api.slac.stanford.edu",
       "ANTHROPIC_AUTH_TOKEN": "<your token>",
       "ANTHROPIC_DEFAULT_SONNET_MODEL": "us.anthropic.claude-sonnet-4-6"
     }
   }
   ```
3. Lock the file permissions:
   ```bash
   chmod og-rwx ~/.claude/settings.json
   ```
4. Start the platform on the SLAC network or VPN. On macOS/Linux the
   `./start_platform.sh` banner shows `AI auth: ~/.claude/settings.json (SLAC
   gateway)`. On any system, with the Guinier app running,
   http://localhost:5109/api/health reports `"credentials": "gateway-token"`.

On Windows the file is `%USERPROFILE%\.claude\settings.json`; create the folder and
file with a text editor (the `chmod` steps do not apply).

**Alternative / override:** export `ANTHROPIC_AUTH_TOKEN` yourself before running
(e.g. from macOS Keychain: `export ANTHROPIC_AUTH_TOKEN="$(security
find-generic-password -s slac-anthropic -w)"`). Environment variables always win
over the settings file. Never put the token in `.env` or anywhere in the repo.

## Other credentials

- **Slack webhook** (Autonomous Watch): `SWAXS_SLACK_WEBHOOK_URL` in `.env`
  (git-ignored). Anyone with the URL can post to the channel: treat it as a secret.
- **SFTP passwords** (Calibration's data copy, SAXSpoint file transfer): typed in
  the app and kept for the session only, never saved. For a key, only its path is
  stored (e.g. `saxspoint.transfer.key_path`), never the key itself.
- The hub, Guinier and the reactor refuse cross-site requests, so another web page
  open in the same browser cannot drive the pumps or the X-ray instrument.

## Rotation & exposure

- If the token may have been exposed (committed, shared, pasted), notify
  `#slac-it-ai` immediately to **revoke and rotate**, then store the new one.
- Don't share your token; if a colleague needs access, they request their own.
- Quick repo check (should print nothing):
  ```bash
  git log -p -S ANTHROPIC_AUTH_TOKEN ; git log -p -S ANTHROPIC_API_KEY
  ```

## Compliance notes

- The endpoint **must** be a `slac.stanford.edu` URL at SLAC — using
  `api.anthropic.com` there is a policy violation.
- `.env` is git-ignored. If you keep one for local non-secret config, lock it:
  `chmod 600 .env`.
- Feedback / questions: Slack `#slac-it-ai`.
