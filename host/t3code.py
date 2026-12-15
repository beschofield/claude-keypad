"""Find and open a Claude session's thread in the T3 Code desktop app.

T3 Code runs Claude Code through the Agent SDK without limiting its settings,
so the keypad hooks in ~/.claude/settings.json fire in T3 sessions as they do
in a terminal. The Claude session id is T3's "native" id for the thread; T3's
own thread id and environment id (which its links need) are looked up in its
local data folder on the machine where Claude runs (T3 on the Mac can drive
a T3 server on Linux), read-only. The hook does the lookup there and sends
"<env>/<thread>" with its events, so the Mac can open threads from either:

    <T3 home>/userdata/environment-id
    <T3 home>/userdata/statev2.sqlite   (provider_threads: native id -> thread)

Only the thread id is read. Messages, titles and anything else are never
touched. The thread is then opened with t3code://threads/<env>/<thread>, the
same link T3's own notifications use.
"""

import glob
import json
import os
import sqlite3
import subprocess
from urllib.parse import quote

import bridge_config as cfg


def home():
    return os.path.expanduser(cfg.T3_HOME or os.environ.get("T3CODE_HOME") or "~/.t3")


def _state_db(userdata):
    db = os.path.join(userdata, "statev2.sqlite")
    if os.path.exists(db):
        return db
    # A later T3 version may bump the number; take the newest one there.
    found = sorted(glob.glob(os.path.join(userdata, "statev*.sqlite")))
    return found[-1] if found else None


def thread_ref(session_id):
    """("<env>/<thread>", None) for this Claude session's T3 thread on this
    machine, or (None, why not)."""
    userdata = os.path.join(home(), "userdata")
    try:
        with open(os.path.join(userdata, "environment-id")) as f:
            env_id = f.read().strip()
    except OSError:
        return None, "no T3 Code data in %s" % home()
    db = _state_db(userdata)
    if not env_id or not db:
        return None, "no T3 Code data in %s" % home()
    try:
        con = sqlite3.connect("file:%s?mode=ro" % quote(db), uri=True, timeout=1)
        try:
            rows = con.execute(
                "SELECT thread_id, payload_json FROM "
                "orchestration_v2_projection_provider_threads "
                "WHERE thread_id IS NOT NULL AND payload_json LIKE ?",
                ("%" + session_id + "%",)).fetchall()
        finally:
            con.close()
    except sqlite3.Error as e:
        return None, "couldn't read T3 Code's thread list (%s)" % e
    for thread_id, payload in rows:
        try:
            native = (json.loads(payload).get("nativeThreadRef") or {}).get("nativeId")
        except ValueError:
            continue
        if native == session_id:
            return "%s/%s" % (env_id, thread_id), None
    return None, "no T3 thread for this session"


def open_thread(session_id, ref=None):
    """Bring this session's thread up in T3 Code: (ok, what happened).
    `ref` is "<env>/<thread>" from the hook; without it, look it up here."""
    if not ref:
        ref, why = thread_ref(session_id)
        if not ref:
            return False, why
    env_id, _, thread_id = ref.partition("/")
    if not env_id or not thread_id:
        return False, "bad T3 thread reference"
    url = "t3code://threads/%s/%s" % (quote(env_id, safe=""), quote(thread_id, safe=""))
    r = subprocess.run(["open", url], capture_output=True, text=True, timeout=5)
    if r.returncode:
        return False, "open failed: %s" % (r.stderr.strip() or r.returncode)
    return True, "opened in T3 Code"
