"""Every documentation screenshot, as data for tools/screenshots.py: the page, its theme and size, the
stand-in's scene (web/dev/scenes.ts) and what is pressed before the picture is taken."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Shot:
    name: str
    route: str                      # the dashboard's hash route, a file under docs/, or text: (terminal_page.py)
    theme: str = "dark"
    width: int = 1440
    height: int = 900
    env: dict[str, str] = field(default_factory=dict)
    prefs: dict[str, str] = field(default_factory=dict)
    script: str = ""                # run once the page has its data
    wait: float = 4.0
    clip: tuple[int, int] | None = None  # only this part of the page: from the top, and how high


CLEAN = {"MULEBOX_MOCK_CLEAN": "1", "MULEBOX_MOCK_ASKS": "none"}  # no agent request but where shown
ASKS = {**CLEAN, "MULEBOX_MOCK_ASKS": "two"}
# The Settings window (M33.11): open it, then a category (and a part of it) by its words.
def settings(*cats: str, then: str = "") -> str:
    clicks = "".join(f" [...document.querySelectorAll('.set-cat')].find(b => b.textContent.startsWith('{c}')).click();"
                     " await new Promise(r => setTimeout(r, 500));" for c in cats)
    return ("(async () => { document.querySelector('button[aria-label=\"Settings\"]').click();"
            f" await new Promise(r => setTimeout(r, 1200));{clicks} {then} }})()")


JOBS = ("[...document.querySelectorAll('h1,h2,h3')].find(h => h.textContent.trim() === 'Jobs')"
        "?.scrollIntoView(); window.scrollBy(0, -60)")  # the Jobs box at the top
NOTICES = "document.querySelector('button[aria-label^=\"Notices\"]').click();"
REMOTE = ("[...document.querySelectorAll('h1,h2,h3')].find(h => h.textContent.trim() === 'Remote access')"
          "?.scrollIntoView(); window.scrollBy(0, -76)")
RELAY = REMOTE.replace("'Remote access'", "'Relay'")  # a dev machine's own page begins with it
SHOTS = [
    # The README's: two busy nodes with agents' jobs and a CI run, no warning first.
    Shot("readme-dark", "#/", height=940, env={**CLEAN, "MULEBOX_MOCK_SCENE": "split"}),
    Shot("readme-light", "#/", "light", height=940, env={**CLEAN, "MULEBOX_MOCK_SCENE": "split"}),
    Shot("queue-dark", "#/", height=1500, env=CLEAN),
    Shot("queue-light", "#/", "light", height=1500, env=CLEAN),
    Shot("job-dark", "job:running-agent", height=1120, env=CLEAN),
    Shot("ci-run-light", "job:running-runner", "light", env=CLEAN),
    Shot("history-light", "#/history", "light", env=CLEAN),
    Shot("statistics-dark", "#/stats", height=1200, env=CLEAN),
    Shot("statistics-images-light", "#/stats", "light", height=1060, env=CLEAN,
         script="(async () => { [...document.querySelectorAll('[role=tab]')].find(t => t.textContent.trim() === 'Docker images').click();"
                " await new Promise(r => setTimeout(r, 400)); })()"),
    Shot("machines-dark", "#/machines", height=1160, env={**CLEAN, "MULEBOX_MOCK_MACHINES": "5"}),
    Shot("cpu-compact-light", "#/", "light", env={**CLEAN, "MULEBOX_MOCK_CORES": "32"},
         prefs={"mulebox-cpu-view": "compact"}),
    Shot("phone-dark", "#/", width=390, height=844, env=CLEAN),
    Shot("node-settings-dark", "#/", env=CLEAN,
         script=settings("Nodes", "build-1")),
    Shot("owner-room-light", "#/", "light", height=1300, env=CLEAN,
         script=settings("Nodes", "build-1",
                         then="document.querySelector('section[aria-label=\"Room for you\"]')?.scrollIntoView({block: 'center'});")),
    Shot("usage-dark", "#/usage", height=900, env=CLEAN,
         script="[...document.querySelectorAll('h1,h2,h3')].find(h => h.textContent.trim() === 'Usage')"
                "?.scrollIntoView(); window.scrollBy(0, -76)"),
    Shot("order-light", "#/", "light", height=1700, env={**CLEAN, "MULEBOX_MOCK_SCENE": "order"},
         script=settings("Rules")),
    Shot("downloads-dark", "#/", height=700, env={**CLEAN, "MULEBOX_MOCK_SCENE": "downloads"},
         script="[...document.querySelectorAll('h1,h2,h3')].find(h => h.textContent.trim() === 'Jobs')"
                "?.scrollIntoView(); window.scrollBy(0, -88)"),
    Shot("waiting-downloads-dark", "#/", height=1000, env={**CLEAN, "MULEBOX_MOCK_SCENE": "ahead"}, script=JOBS),
    Shot("fresh-data-light", "#/", "light", height=1000, env={**CLEAN, "MULEBOX_MOCK_SCENE": "fresh"},
         script=settings("Fresh data")),
    Shot("tests-light", "#/", "light", height=820, env={**CLEAN, "MULEBOX_MOCK_SCENE": "tests"},
         script="(async () => { [...document.querySelectorAll('[role=tab]')]"
                ".find(t => t.textContent.startsWith('Recent')).click();"
                " await new Promise(r => setTimeout(r, 300));"
                " [...document.querySelectorAll('h1,h2,h3')].find(h => h.textContent.trim() === 'Jobs')"
                ".scrollIntoView(); window.scrollBy(0, -60); })()"),
    Shot("tests-job-dark", "#/job/job-01EXAMPLEX5A1E5", height=860,
         env={**CLEAN, "MULEBOX_MOCK_SCENE": "tests"},
         script="[...document.querySelectorAll('a,button')].find(a => a.textContent.includes('Back to the queue'))"
                "?.scrollIntoView(); window.scrollBy(0, -76)"),
    Shot("pauses-light", "#/", "light", height=720, env={**CLEAN, "MULEBOX_MOCK_SCENE": "pauses"}, script=NOTICES),
    Shot("holds-dark", "#/", height=860, env={**CLEAN, "MULEBOX_MOCK_SCENE": "holds"},
         script="[...document.querySelectorAll('h1,h2,h3')].find(h => h.textContent.trim() === 'Jobs')"
                "?.scrollIntoView(); window.scrollBy(0, -60)"),
    Shot("files-light", "#/job/job-01EXAMPLEF1LE01", "light", height=1000,
         env={**CLEAN, "MULEBOX_MOCK_SCENE": "holds"},
         script="document.querySelector('section[aria-label=Files]')?.scrollIntoView(); window.scrollBy(0, -76)"),
    Shot("stuck-dark", "#/", height=760, env={**CLEAN, "MULEBOX_MOCK_SCENE": "looks"},
         script="[...document.querySelectorAll('h1,h2,h3')].find(h => h.textContent.trim() === 'Jobs')"
                "?.scrollIntoView(); window.scrollBy(0, -60)"),
    Shot("storage-dark", "#/storage/projects", height=1180, env=CLEAN,
         script="(async () => { [...document.querySelectorAll('button[aria-expanded]')]"
                ".find(b => b.textContent.includes('example-app')).click();"
                " await new Promise(r => setTimeout(r, 300));"
                " document.querySelector('section[aria-label=Storage]').scrollIntoView(); window.scrollBy(0, -60); })()"),
    Shot("storage-history-light", "#/storage/history", "light", height=760, env=CLEAN,
         script="(async () => { const h = document.querySelector('section[aria-label=\"Cleanup history\"]');"
                " const rows = h.querySelectorAll('button[aria-expanded]'); rows[0].click(); rows[5].click();"
                " await new Promise(r => setTimeout(r, 300)); h.scrollIntoView(); window.scrollBy(0, -60); })()"),
    Shot("storage-settings-light", "#/", "light", height=1640, env=CLEAN,
         script=settings("Storage", "build-1")),
    Shot("resting-dark", "#/", height=900, env={**CLEAN, "MULEBOX_MOCK_SCENE": "resting", "MULEBOX_MOCK_MACHINES": "3"},
         script=NOTICES),
    Shot("low-space-light", "#/", "light", height=640, env={**CLEAN, "MULEBOX_MOCK_SCENE": "lowspace"}, script=NOTICES),
    Shot("storage-review-dark", "#/", env={**CLEAN, "MULEBOX_MOCK_SCENE": "lowspace"},
         script=f"(async () => {{ {NOTICES} await new Promise(r => setTimeout(r, 600));"
                " [...document.querySelectorAll('button')].find(b => b.textContent === 'Review what goes').click(); })()"),
    Shot("notices-light", "#/", "light", height=1100, env={**CLEAN, "MULEBOX_MOCK_SCENE": "notices"},
         script=NOTICES),
    Shot("quick-dark", "#/", height=860, env={**CLEAN, "MULEBOX_MOCK_SCENE": "quick"},
         script=JOBS),
    Shot("upgrade-light", "#/", "light", height=820, env={**CLEAN, "MULEBOX_MOCK_SCENE": "upgrade"},
         script=JOBS),
    Shot("ask-review-dark", "#/", height=860, env={**CLEAN, "MULEBOX_MOCK_ASKS": "one"},
         script="(async () => { document.querySelector('button[aria-label^=\"Notices\"]').click();"
                " await new Promise(r => setTimeout(r, 600));"
                " [...document.querySelectorAll('button')].find(b => b.textContent.trim() === 'Review').click(); })()"),
    Shot("agents-light", "#/", "light", height=640, env=CLEAN,
         script=settings("Agents")),
    Shot("settings-history-light", "#/storage/history", "light", height=760, env=ASKS,
         script="(async () => { await new Promise(r => setTimeout(r, 800));"
                " const h = document.querySelector('section[aria-label=\"Settings history\"]');"
                " h.scrollIntoView(); window.scrollBy(0, -60); })()"),
    Shot("password-light", "#/", "light", height=940, env={**CLEAN, "MULEBOX_MOCK_PASSWORD": "on"},
         script=settings("Password")),
    Shot("password-ask-dark", "#/settings/password", height=1040, env={**CLEAN, "MULEBOX_MOCK_PASSWORD": "asked"}),
    Shot("light-jobs-light", "#/", "light", height=1100, env=CLEAN, script=settings("Light jobs")),
    Shot("mirrors-dark", "#/", height=900, env=CLEAN, script=settings("Docker mirrors")),
    Shot("bar-icon-light", "#/", "light", height=1000, env=CLEAN, script=settings("Bar icon")),
    Shot("where-jobs-go-light", "#/", "light", height=1000, env={**CLEAN, "MULEBOX_MOCK_MACHINES": "4", "MULEBOX_MOCK_SCENE": "where"},
         script=settings("Nodes")),
    Shot("remote-dark", "#/remote", height=1060, env={**CLEAN, "MULEBOX_MOCK_SCENE": "remote"}, script=REMOTE),
    Shot("remote-several-dark", "#/remote", height=780, env={**CLEAN, "MULEBOX_MOCK_SCENE": "remote-several"}, script=REMOTE),
    Shot("away-remote-dark", "#/remote", height=670, env={**CLEAN, "MULEBOX_MOCK_SCENE": "away"}, script=RELAY),
    Shot("relay-switch-dark", "#/remote", height=760, env={**CLEAN, "MULEBOX_MOCK_SCENE": "away-relay-off"}, clip=(390, 320)),
    Shot("relay-off-light", "#/", "light", height=700, env={**CLEAN, "MULEBOX_MOCK_SCENE": "away-relay-off"}),
    Shot("question-dark", "#/ask/ask-000000000001", width=820, height=480, env={**CLEAN, "MULEBOX_MOCK_SCENE": "away-ask"}),
    Shot("relay-alarm-light", "#/", "light", height=700, env={**CLEAN, "MULEBOX_MOCK_SCENE": "remote-decoy"}, script=NOTICES),
    Shot("help-dark", "text:help", width=820),
    Shot("status-dark", "text:status", width=820),
    Shot("starts-light", "#/", "light", height=820, env={**CLEAN, "MULEBOX_MOCK_SCENE": "starts"}, script=JOBS),
    Shot("offers-dark", "#/", height=720, env=CLEAN,
         script="[...document.querySelectorAll('button')].find(b => b.textContent.startsWith('What it offers')).click()"),
    Shot("sign-in-light", "page:login.html", "light", width=1000, height=640, env=CLEAN, wait=2.0),
    Shot("sign-in-dark", "page:login.html", width=1000, height=640, env=CLEAN, wait=2.0),
    Shot("design-system-light", "file:design-system/specimen.html", "light", height=1100, wait=2.0,
         script="document.documentElement.dataset.theme === 'dark' && document.getElementById('theme-toggle').click()"),
]
