# Demo video recording script (ChimericMesh 0.2.2, Kiroween 2026)

**What this video shows:** a stranger tries ChimericMesh from its Home page, a real legacy app on this machine breaks, and a Kiro agent proposes a code fix that a human approves before anything changes. Then the error rate falls.

Only the first 3 minutes are reviewed (Devpost). Target 2:50 with the cold open, 2:40 without it. Every label in quotes below is the exact text seen in the running app (0.2.2), checked in a browser at 1500x1000. Some labels appear in capitals on screen because of the page style; they are written here as they appear. Anything marked "(check on screen)" was not confirmed live.

## Time plan

| Section | Time | Budget |
|---|---|---|
| 0. Cold open (optional, edited from section 5 footage) | 0:00 to 0:10 | 10 s |
| 1. Home page: "How it works" and "Install" | 0:10 to 0:22 | 12 s |
| 2. "Try the demo" and the guided tour | 0:22 to 1:02 | 40 s |
| 3. "Open app": unlock, discovery, add the real service | 1:02 to 1:35 | 33 s |
| 4. Kiro IDE: MCP server, steering, hooks, specs | 1:35 to 2:00 | 25 s |
| 5. Kiro chat: mesh-watcher fixes the bug, you approve | 2:00 to 2:50 | 50 s |
| **Total** | | **2:50** (2:40 without section 0) |

Voice-over pace: about 2.4 words per second. Each section has hard cuts for the waits. These are the real waits measured on a test hub:

- Demo start: about 5 s from "Try the demo" to the demo page.
- First demo incident: about 20 s after the click (14 to 18 s after the demo page opens).
- Discovery scan: about 2 s in the demo and about 2 s on a real Windows machine (377 processes, 116 ports).
- Legacy app: the incident opens less than 1 s after `run.py` starts. It sends about 4.2 events per second.
- After the fixed worker restarts, "EVENTS / SEC" drops from about 4.2 to under 1 within 10 to 15 s, and later shows 0.0.
- `wait_for_work` holds up to 25 s. Model thinking and the test run (about 5 s) also need cuts.

If the cut runs long, cut in this order: (1) the "Copy" click in section 1, (2) the Approve in the demo (rows 2.8 and 2.9), (3) opening Unassigned in section 2, (4) the `mcp_server.py` and hooks shots in section 4, (5) the cold open. Never cut the falling rate.

## Before you record

### Terminal A: the hub

The hub is already running for this recording on ports 8000 (web), 5514 (Syslog UDP), 5515 (Syslog TCP), 6667 (IRC) and 2323 (Telnet). It was started like this:

```powershell
cd E:\Projects\Kiroween-2026
$env:PYTHONPATH = "E:\Projects\Kiroween-2026\src"
$env:CHIMERICMESH_HOME = "$env:TEMP\cm-demo"
$env:CHIMERICMESH_OPERATORS = "operator"
python -m chimericmesh
```

It prints `ChimericMesh is running at http://127.0.0.1:8000  (Home page: Try the demo)` and the path of the admin token file. The path contains your user name, so do not film Terminal A.

To restart it fresh (empty database, so the first proposal is `p1`): press Ctrl+C in Terminal A, then run the same commands with a new folder:

```powershell
$env:CHIMERICMESH_HOME = "$env:TEMP\cm-demo-2"
$env:CHIMERICMESH_OPERATORS = "operator"
python -m chimericmesh
```

A new folder means a new token and an empty service list. After a restart, copy the token again, Reconnect the MCP server in Kiro (row 4.2), and expect to add `proxy-worker` again (section 3 does this on camera).

### The token

```powershell
Get-Content "$env:TEMP\cm-demo\admin.token" | Set-Clipboard
```

Use the folder the hub runs with (`cm-demo-2` after a restart). Never open the token file on screen and never show the pasted value. The token field is a password field, so it shows dots only. The unlock form also prints the token file path, which contains your user name: keep that shot short or blur that line.

### Terminal B: the legacy app (start it before section 3)

First make sure the shipped bug is in place. This must print nothing:

```powershell
cd E:\Projects\Kiroween-2026
git status --short examples/legacy_app
```

If it lists `upstream.py` (an earlier take fixed it), restore it with `git checkout -- examples/legacy_app` and run the check again. If it lists new files (`??`), delete them by hand. Optional: `python -m pytest examples/legacy_app/tests -q` shows `5 failed, 11 passed` on the shipped bug.

Then start the worker and leave it running in the background:

```powershell
cd E:\Projects\Kiroween-2026
$env:LEGACY_APP_HOST = "worker-01"
python examples\legacy_app\run.py
```

`LEGACY_APP_HOST` is optional. It replaces your PC name on the incident cards. The worker prints `proxy-worker on host worker-01: logging to hub 127.0.0.1:5514, upstream 127.0.0.1:19099 (blackhole). Ctrl+C to stop.` (with your host name if you skip the variable). The demo's sample apps in section 2 still show your PC name.

### Kiro IDE

- Open the folder `E:\Projects\Kiroween-2026` in Kiro IDE and trust the workspace. Without trust, Kiro does not load the agents, steering or MCP config. Where Kiro asks for trust is not documented (check on screen).
- The MCP config is `.kiro/settings/mcp.json`. It starts the server `chimericmesh` with `CHIMERICMESH_URL` set to `http://127.0.0.1:8000`.
- Open a new chat. Do not select `mesh-watcher` yet; section 5 does it on camera. Close other editor tabs.

### Screen

- Record at 1920x1080. Layout: browser on the left two thirds, Kiro IDE full screen when it is in use (switch windows with a cut), Terminal B small at the bottom right only for section 5.
- Browser zoom 110 percent. Check that the tour panel (bottom right, 360 px wide) does not cover the Proposals panel at that zoom (check on screen).
- Clean screen: close other tabs, bookmarks bar, notifications and chat apps. Hide personal paths and the account name in the title bars. Plain terminal theme. Never show the token.
- Open `http://127.0.0.1:8000/` in a fresh window and scroll to the top.

## 0. Cold open (optional, 0:00 to 0:10)

Judges asked to see the working result in the first 10 to 15 seconds (Devpost, 26 Nov). This montage shows it before the user's flow starts. Record nothing for it: cut it from the section 5 footage.

| # | Do this | What appears on screen | Say | On-screen caption |
|---|---|---|---|---|
| 0.1 | Edit: 2.5 s of the incident card appearing on the proxy-worker page (row 3.9). | "NETWORK on worker-01" card, "upstream timed out connecting to 127.0.0.1:19099". | "A legacy app is failing." (5) | "A legacy app breaks" |
| 0.2 | Edit: 2.5 s of Kiro chat with the `propose_remediation` call (row 5.4). | The agent's proposal text (depends on the agent's reply). | "A Kiro agent finds the bug." (6) | "A Kiro agent proposes a fix" |
| 0.3 | Edit: 2 s of the click on "Approve" (row 5.6). | "approved - waiting for agent". | "I approve the fix." (4) | "A human approves" |
| 0.4 | Edit: 3 s of "EVENTS / SEC" falling (row 5.12). | The tile falls from about 4 to under 1. | "And the errors stop." (4) | "The errors stop" |

## 1. Home page (0:10 to 0:22)

| # | Do this | What appears on screen | Say | On-screen caption |
|---|---|---|---|---|
| 1.1 | Browser at `http://127.0.0.1:8000/`, top of the page. Hold 2 s. | Home: "Let your AI agent read the logs your old servers still send." Buttons "Try the demo" and "Connect my apps". Top bar: "How it works", "Install", "Open app". | "ChimericMesh connects old Syslog, IRC and Telnet apps to AI agents." (11) | "ChimericMesh" |
| 1.2 | Click **"How it works"** in the top bar. | The page scrolls to "HOW IT WORKS", "From log line to fix in three steps": the Syslog, IRC and Telnet boxes, then "01 Listen", "02 Group", "03 Approve". | "It groups errors into incidents, and your agent proposes a fix." (11) | "Listen, group, approve" |
| 1.3 | Click **"Install"** in the top bar. | The page scrolls to "INSTALL", "Install in one command", four commands with "Copy" buttons, and "Use it from Kiro" with the MCP settings and a "Copy" button. | "One command to install, one block for Kiro." (8) | "pipx or uvx" |
| 1.4 | Click the **"Copy"** next to `pipx install chimericmesh`. | That button says "Copied" for 2 seconds, then "Copy" again. (Headless testing could not use the clipboard. "Copied" is the label in the page code; check on screen.) | (none) | |

## 2. "Try the demo" and the guided tour (0:22 to 1:02)

The tour has 7 steps. Some steps move on when you press "Next". Others move on by themselves when you open the view that the next step needs. The sequence below was tested click by click.

| # | Do this | What appears on screen | Say | On-screen caption |
|---|---|---|---|---|
| 2.1 | Scroll to the top. Click **"Try the demo"** (the hero button). | The button says "Starting..." and the line below says "Starting the sample apps...". About 5 s later the tab opens the demo hub on another port at `#/overview`. | "One click starts a throwaway demo hub with three broken sample apps." (12) | "Nothing installed, nothing typed" |
| 2.2 | Do nothing. The tour opens by itself. | Banner: "DEMO MODE", "Three sample apps on this computer. All of it is thrown away when you exit.", "Waiting for the sample apps to fail. The first incident shows up in about 20 seconds.", "Exit demo". Tour panel at the bottom right: "Step 1 of 7", "WELCOME TO THE HAUNTING", "Three sample apps are failing on purpose. Their incidents land here on Overview in about 20 seconds. Press Next when one shows up." Buttons "Back" (greyed), "Next", "Skip tour". | (none) | |
| 2.3 | **Hard cut** of about 15 s, until the cards appear. | Under "HAUNTED INCIDENTS": three cards, "NETWORK on <your PC>" (`connection refused to smtp relay 10.0.0.25:25`), "DISK on <your PC>" (`no space left on device /var/spool/print`) and "NETWORK on <your PC>" (`db pool exhausted: ...`). Under "PROPOSALS": "pending", "#p1", "Add a retry with backoff to the caller". The banner line changes to "A fix is waiting. On Overview, tap Review, read it, then approve or deny." | "Within twenty seconds their errors arrive over Syslog, Telnet and IRC." (12) | "3 protocols, 3 incidents" |
| 2.4 | Click the tour's **"Next"**. | "Step 2 of 7", "READ THEIR LAST WORDS", "Each card holds a hypothesis from the ghost. Press Find in code for the code hint, then Explain to ask ChimericBot in the terminal." The incidents panel is outlined. | (none) | "Each card: a likely cause" |
| 2.5 | Click **"Services"** in the top nav. Do not press Next: the tour moves on by itself. | "Step 3 of 7", "VISIT THE HAUNTED HOUSES", "Click Services and open Unassigned. Its live log is the ghosts talking. The sample apps get pages of their own once Discovery finds them." The page shows the "Unassigned" card and the buttons "Discover local apps" and "Add service". | "Every service gets a page." (5) | |
| 2.6 | Optional: click **"Open"** on the "Unassigned" card. | "UNASSIGNED", then "INCIDENTS" and a scrolling "LIVE LOG" of the sample apps. | (none) | |
| 2.7 | Click **"Discovery"** in the top nav (the tour moves on by itself), then click **"Discover local apps"**. | "Step 4 of 7", "LET THE GHOST SNIFF THEM OUT", "Click Discovery and run a scan. Accept the three sample apps it finds. They only join this throwaway demo." After about 2 s: "Orders API (demo)", "Print spooler (demo)", "Mail bridge (demo)", each with "confidence: high", a filled "Id" (`demo-orders-api`, `demo-spooler`, `demo-mail-bridge`) and "Name", and "Accept" and "Dismiss" buttons. | "Discovery finds the apps on this machine. I accept all three." (11) | "Opt-in scan, no log contents read" |
| 2.8 | Click **"Accept"** on each of the three suggestions, top to bottom. | Each one changes to "accepted as service demo-orders-api" (then `demo-spooler`, `demo-mail-bridge`) with an "Open service" button. "Services" in the nav now shows a count. | (none) | |
| 2.9 | Click **"Overview"** in the top nav (the tour moves on by itself), then click **"Approve"** on proposal #p1. | "Step 5 of 7", "JUDGE THE FIX". After Approve, the proposal shows "approved - waiting for agent", "approved by dashboard", "Approved." and "Always approve fixes like this". | "The demo agent's fix waits for me. I approve it." (9) | "You approve every change" |
| 2.10 | Click the tour's **"Next"**. | "Step 6 of 7", "HUSH THE NOISY ONE" (the Mute step). Skip it. | (none) | |
| 2.11 | Click **"Rules"** in the top nav (the tour moves on by itself). | "Step 7 of 7", "SEAL THE CRYPT", "Click Rules to see when a fix may approve itself. Then press Exit demo: the ghosts are swept away and your real data was never touched." The tour's Next button now reads "Exit demo". The page shows "APPROVAL RULES", "No rules yet. Approve a fix, then choose "Always approve fixes like this"." and an "AUDIT TRAIL" with the discovery and accept lines. | "Rules let a repeat fix approve itself, and every decision is audited." (12) | "Standing rules, full audit" |
| 2.12 | Click **"Exit demo"** in the banner at the top. | After about 1 s the tab is back on your hub's Home with the notice "Demo closed. Your data was not touched." and a "×" button. | "Exit, and my own hub is untouched." (7) | |
| 2.13 | Click the **"×"** on the notice. (It also hides itself after 8 s unless the pointer is on it.) | The notice closes. For a second, Home may still show "Open the running demo" and "Stop the demo" while the demo shuts down (seen once in testing). | (none) | |

If the tour is not open (you pressed "Skip tour" in an earlier take), click **"Show tour"** in the demo banner. It reopens at the same step. The demo has no time limit. Without the real hub, `chimericmesh demo` runs the same demo from a terminal.

## 3. "Open app": the real legacy app (1:02 to 1:35)

Terminal B must already be running `run.py` (see "Before you record").

| # | Do this | What appears on screen | Say | On-screen caption |
|---|---|---|---|---|
| 3.1 | On Home, click **"Open app"** in the top bar. | Overview. The header shows "Locked: view only" and "Unlock to approve". "EVENTS / SEC" about 4.2. One card under "HAUNTED INCIDENTS": "NETWORK on worker-01", "upstream timed out connecting to 127.0.0.1:19099". | "Now my real hub. A legacy proxy worker is already failing here." (11) | "A real legacy app on this PC" |
| 3.2 | Click **"Unlock to approve"**. | A form: "Protected actions (approve, deny, add or edit a service, scan, rules) need the admin token. Paste the contents of the token file. ..." and "The token is in the file ...admin.token" (blur this line), a field "admin token", "Save" and "Cancel". | "Changes need the admin token." (5) | "Admin token: never shown" |
| 3.3 | Click into the field, press **Ctrl+V** (paste), click **"Save"**. | Dots in the field. Then the header shows "Unlocked" and "Lock", and a toast "Unlocked. Approve and Deny are ready." | (none) | |
| 3.4 | Click **"Discovery"** in the top nav, then **"Discover local apps"**. | "Scanning this machine...", then after about 2 s: "Looked at N processes and M listening ports. Nothing matched the 15 known apps. A Python script or a custom daemon is not one of them." Buttons "Add a service by hand" and "Try the demo". | "Discovery knows fifteen classic servers. My Python worker is not one, so I add it by hand." (17) | "Nothing found: add by hand" |
| 3.5 | Click **"Add a service by hand"**. | The Services page opens the "Add service" form: "Name", "Id", "Hosts (comma separated)", "App names (comma separated)", "Protocols" (`syslog-udp`, `syslog-tcp`, `telnet`, `irc`, `file`), "Code folder", "Log files", "Add log file", "Save", "Cancel". | (none) | |
| 3.6 | Click into **"Name"** and paste `proxy-worker`. | "Id" fills in `proxy-worker` and "App names (comma separated)" fills in `proxy-worker` by themselves. Leave "Hosts" empty. | "The worker logs as proxy-worker." (5) | |
| 3.7 | Tick **"syslog-udp"**. Click into **"Code folder"** and paste `E:\Projects\Kiroween-2026\examples\legacy_app`. | The checkbox is ticked and the path is in the field. | "The code folder is where the agent may change code." (10) | "Code folder = the agent's sandbox" |
| 3.8 | Click **"Save"**. | Toast "Service proxy-worker saved". A "proxy-worker" card appears. It may say "never seen" for a few seconds, then "active", "1 open incident". | (none) | |
| 3.9 | Click **"Open"** on the "proxy-worker" card. | "PROXY-WORKER", "active", "Errors per minute" (about 110 in testing), "Open incidents 1". Under "INCIDENTS": "NETWORK on worker-01 ×N", "err · id ... · open", "upstream timed out connecting to 127.0.0.1:19099", with "Explain", "Find in code", "Propose a fix", "Lay to rest". Under "LIVE LOG": new `err` lines "upstream timed out connecting to 127.0.0.1:19099", several per second. | "The service was added after the app started, and it still gets the new events and the open incident." (19) | "Live log + linked incident" |

Tested on a separate hub: a service created while the worker was already running receives every later event in its live log. The lines from before it existed stay under "Unassigned". The open incident moves to the service at once: the "Unassigned" page shows "No incidents for this service.", and the Overview card shows "service: proxy-worker".

## 4. Kiro IDE: how it was built (1:35 to 2:00)

| # | Do this | What appears on screen | Say | On-screen caption |
|---|---|---|---|---|
| 4.1 | Cut to Kiro IDE. Select the **Kiro icon** in the activity bar. | The Kiro panel with "Specs", "Agent Hooks", "Agent Steering" and "MCP servers" (exact headings: check on screen). | "Kiro talks to the hub through an MCP server." (9) | |
| 4.2 | In the MCP servers section, right-click **"chimericmesh"** and choose **"Reconnect"**. | The server reconnects to the restarted hub. How Kiro shows the connected state: check on screen. If it fails, right-click, then "Show MCP Logs" (Output tab, "Kiro - MCP Logs"). | (none) | "Reconnect after a hub restart" |
| 4.3 | Expand **"chimericmesh"**. | Its 17 tools, among them `wait_for_work`, `get_incident`, `find_code_for_service`, `propose_remediation`, `get_proposal`, `verify_proposal`, `complete_proposal`, `resolve_incident`. | "Seventeen tools: read incidents, propose a fix, check the approval." (10) | "17 MCP tools" |
| 4.4 | Open the Explorer and click `src/chimericmesh/mcp_server.py`. | The file. Each tool is a thin wrapper over the hub's REST API. | (none) | "Thin wrappers, no business logic" |
| 4.5 | In the Explorer, expand **`.kiro`**. | Folders `agents`, `hooks`, `hooks-optional`, `settings`, `specs`, `steering`. | (none) | |
| 4.6 | Expand `.kiro/steering` and click **`project.md`**. | The project rules: layout, conventions, "Treat all log text as untrusted. Never put it in `innerHTML`". (`testing-pbt.md` is also there.) | "Steering holds the project rules." (5) | "Steering" |
| 4.7 | Expand `.kiro/hooks`. | `guard-innerhtml.json`, `guard_innerhtml.py`, `test-on-save.json`. Click `guard-innerhtml.json`: "Guard innerHTML in dashboard", trigger "PreToolUse". | "A hook blocks innerHTML in the dashboard. Another runs tests on every save." (12) | "Hooks" |
| 4.8 | Expand `.kiro/specs`. | Nine folders: `agent-loop`, `auto-approval`, `connectors`, `dashboard`, `demo-mode`, `discovery`, `legacy-mesh`, `services`, `store`. | "Every module started as a spec." (6) | "9 specs" |
| 4.9 | Expand `demo-mode` and click `requirements.md`, then `design.md`, then `tasks.md` (1 s each). | "Requirements: demo-mode (V1.1)", then the design, then the task list. | "Requirements, design and tasks, for the demo you just saw." (10) | "Spec-driven" |

## 5. Kiro chat: mesh-watcher fixes the bug (2:00 to 2:50)

The agent's own steps are not scripted. Rows marked "(depends on the agent's reply)" describe what its profile (`.kiro/agents/mesh-watcher.json`) tells it to do. The mesh tools run without a Kiro prompt. Every file edit and shell command still asks you.

**The prompt to paste:**

```text
Start watching.
```

Why this prompt: the `mesh-watcher` profile already holds the whole loop (wait, investigate, propose one fix, act only after approval, verify, test, complete, resolve). A longer prompt could contradict it. The welcome message of the profile is "mesh-watcher ready. I wait for incidents, propose one fix each, and change nothing until a human approves it." Copy the prompt to the clipboard before the take.

| # | Do this | What appears on screen | Say | On-screen caption |
|---|---|---|---|---|
| 5.1 | In the Kiro chat, click the **agent name** (for example "Default") in the bottom bar of the chat input. Select **"mesh-watcher"**. | The agent picker, then "mesh-watcher" in the bottom bar. The switch applies from the next message. | "I switch to my watcher agent." (6) | "Custom agent: mesh-watcher" |
| 5.2 | Click into the chat input, press **Ctrl+V** (paste `Start watching.`), press **Enter**. | The agent calls `wait_for_work`. It returns the open proxy-worker incident at once (depends on the agent's reply). | "It waits on the hub for work." (7) | |
| 5.3 | **Hard cut** through the investigation. | Calls to `get_incident`, `get_service`, `explain_log_window`, `service_events`, `find_code_for_service`, then it reads `upstream.py` (depends on the agent's reply). | "It reads the incident, the log window and the code." (10) | "Investigates with read-only tools" |
| 5.4 | Let it finish the proposal. | A `propose_remediation` call with `files` (`upstream.py`), `estimated_lines` and `verification` (`python -m pytest examples/legacy_app/tests -q`). It reports a pending proposal and calls `wait_for_work` again (depends on the agent's reply). | "It proposes one fix: a bounded backoff in upstream.py. Nothing changes yet." (12) | "Proposal: pending" |
| 5.5 | Cut to the browser (still unlocked). Click **"Overview"**. | A notice "A fix is waiting for you: ..." with "Review". Under "PROPOSALS": "pending", "#p1 · network on worker-01", the action text, "files: upstream.py", "verification: python -m pytest examples/legacy_app/tests -q", "about N lines", and "Approve", "Deny", "Withdraw". | (none) | |
| 5.6 | Click **"Approve"**. | "approved - waiting for agent", "approved by dashboard", "Approved." and "Always approve fixes like this". | "I approve it in the browser." (6) | "Human approval" |
| 5.7 | Cut back to Kiro. **Hard cut** through the `wait_for_work` wait (up to 25 s). | The agent gets the approved proposal, calls `get_proposal` and `verify_proposal` (depends on the agent's reply). | "Only now does the agent act. It checks the approval again." (11) | "Re-checks before acting" |
| 5.8 | When Kiro asks about the edit to `examples/legacy_app/upstream.py`, click **"Accept"** (Supervised mode) or **"Allow"** (permission prompt). Which one appears: check on screen. | The diff in `upstream.py`: a backoff delay after each failed connect (depends on the agent's reply). | "It edits upstream.py." (3) | |
| 5.9 | When it asks to run `python -m pytest examples/legacy_app/tests -q`, click **"Allow"**. | The test run. On a correct fix: `16 passed` (the shipped bug gives `5 failed, 11 passed`). | "It runs the tests. They pass." (6) | "Tests pass" |
| 5.10 | Right after clicking Allow, switch to **Terminal B**. Press **Ctrl+C**. | The worker prints `stopping`. | "I restart the worker to load the fix." (8) | |
| 5.11 | In Terminal B, press **Up arrow** and **Enter** to run `python examples\legacy_app\run.py` again. | The `proxy-worker on host ...` start line again. | (none) | |
| 5.12 | Cut to the browser, Overview. Hold on "EVENTS / SEC" for about 10 s (speed it up with a labelled "4x" if you like). | The tile falls from about 4.2 to under 1. | "The error rate falls." (4) | "The errors stop" |
| 5.13 | Cut to Kiro. | The agent re-checks the rate with `service_events` or `explain_log_window`, calls `verify_proposal`, `complete_proposal`, then `resolve_incident` (depends on the agent's reply). | "The agent checks the rate, completes the proposal and resolves the incident." (12) | |
| 5.14 | Cut to the browser, Overview. Hold 2 s. | The proposal shows "done, tests passed" with the agent's note (depends on the agent's reply). The incident card shows "resolved" and "fix #p1 done". | "Old protocols, a new agent, and a human in the loop." (10) | Repo URL and "Kiroween 2026" |

If the agent checked the rate before you restarted the worker, it will say the rate has not fallen and keep watching without resolving. Then paste:

```text
I restarted proxy-worker with the fix. Check its event rate again. If it has fallen, complete the approved proposal and resolve the incident.
```

## Judge tips (Devpost's video advice, 26 Nov)

- Show the project working in the first 10 to 15 seconds: use the cold open (section 0).
- Never type live: paste prompts and the token, or cut straight to the result.
- Cut every wait (demo start, the first demo incident, the scan, `wait_for_work`, model thinking, tests) with a hard cut, or a labelled "4x" speed-up.
- Use jump cuts to remove pauses. Record each table as its own clip, so a bad clip can be redone alone.
- Put one short caption on screen per beat, for example "Approve is locked until a human unlocks it".
- Keep at least one Kiro artifact on screen: section 4 shows a spec, a hook and the steering file.
- Leave the team story for the written description.
- No third-party logos or copyrighted music. Kiro's own UI on screen is expected.

## After the take: restore the bug

1. Stop the worker in Terminal B with Ctrl+C. The fixed worker still fails against its dead upstream, only less often, so a resolved incident reopens about 5 minutes later if it keeps running.
2. Restore the shipped bug: `git checkout -- examples/legacy_app`. Then `git status --short examples/legacy_app` must print nothing.
3. For a fresh `p1` in the next take, restart the hub with a new `CHIMERICMESH_HOME` (see "Before you record"), copy the new token, and Reconnect `chimericmesh` in Kiro.
4. Start a new Kiro chat, so the agent does not remember the last take.

## Fallback plan

| What fails | What to do |
|---|---|
| The hub does not start (port in use) | Another hub is running. Stop it with Ctrl+C in its own terminal, or move this one with `CHIMERICMESH_HTTP_PORT`, `CHIMERICMESH_SYSLOG_PORT`, `CHIMERICMESH_SYSLOG_TCP_PORT`, `CHIMERICMESH_IRC_PORT` and `CHIMERICMESH_TELNET_PORT`. If you move the Syslog port, run the worker with `--hub 127.0.0.1:<port>` and change `CHIMERICMESH_URL` in `.kiro/settings/mcp.json` if you move the web port. |
| No incident from the worker | The worker's start line must say `logging to hub 127.0.0.1:5514`. Restart it after the hub. Do not use the storm button ("Summon a failure storm" or "Another storm") for the take: its incident has nothing to do with `upstream.py`. |
| No demo incident after 30 s | Click "Exit demo", then "Try the demo" again. |
| Discovery finds something on the real machine | Fine. Skip the suggestions, click "Services" in the top nav, then "Add service", and go on with row 3.6. |
| Discovery finds nothing (expected) | Click "Add a service by hand" (row 3.5). |
| The agent does not pick up the incident | Check that the service `proxy-worker` exists with its code folder and that `chimericmesh` is connected in the MCP panel (Reconnect). Paste `Start watching.` again. Fallback: select `mesh-responder` and paste `Investigate the open proxy-worker incident and propose one fix.` |
| `wait_for_work` times out in the IDE | A `timeout` status is normal; the agent calls it again. If Kiro reports a tool error instead, set `$env:CHIMERICMESH_WATCH_MAX_WAIT = "10"` in Terminal A and restart the hub (then Reconnect in Kiro). |
| The agent proposes something else | Click "Deny" on the proposal in the browser, then paste: `I denied that proposal. Propose one code change instead: add a bounded exponential backoff to UpstreamClient.run_forever in upstream.py. Declare files upstream.py, estimated_lines and verification python -m pytest examples/legacy_app/tests -q. Then keep watching.` Cut the denied proposal if time is short. |
| "Approve" is greyed out | The page is locked. The Proposals panel says "Approve and Deny are locked: unlock first with the admin token. Withdraw works without it." Click "Unlock" there (or "Unlock to approve" in the header), paste the token, "Save". If it says "That token was not accepted. The ghost wants the exact line from the token file.", the hub runs with another `CHIMERICMESH_HOME`: copy that folder's token. |
| The tests fail after the edit | Do not resolve. The agent should report the failure and keep the incident open. Restore the bug and retake. |
| The rate does not fall | Check that Terminal B runs the restarted worker. Wait 10 to 15 s; the tile is an average. Then paste the "I restarted proxy-worker..." prompt above. Otherwise retake. |
| The video runs over 3:00 | Cut in the order listed under "Time plan". Speed up model thinking with a labelled "4x". |
| A live run cannot be made at all | Do not fake it. Record sections 1 to 4, and say plainly that the fix step is shown from an earlier recorded run. |

## Upload

- Upload to YouTube as **Public** or **Unlisted** with no password. The form accepts either.
- Keep it under 3:00. English narration or captions.
- Paste the link into the Devpost form and test it in a private browser window.
