"""Bring a Ghostty terminal to the front, using Ghostty's own AppleScript.

Only two things are ever done to Ghostty: list terminals' tty / pid / working
directory, and `focus` one. Nothing is typed into a terminal, and titles and
contents are never read.

macOS asks once for permission for whatever runs this to control Ghostty
(System Settings > Privacy & Security > Automation).
"""

import subprocess

# Values arrive as arguments (argv), never pasted into the script text.
_FOCUS = r'''
on run argv
    set wantTty to item 1 of argv
    set wantCwd to item 2 of argv
    if application "Ghostty" is not running then return "ghostty-not-running"
    set shortTty to wantTty
    if wantTty starts with "/dev/" then set shortTty to text 6 thru -1 of wantTty
    tell application "Ghostty"
        if wantTty is not "" then
            set hits to (every terminal whose tty is wantTty or tty is shortTty)
            if (count of hits) > 0 then
                focus (item 1 of hits)
                activate
                return "focused-by-tty"
            end if
        end if
        if wantCwd is not "" then
            set hits to (every terminal whose working directory is wantCwd)
            if (count of hits) is 1 then
                focus (item 1 of hits)
                activate
                return "focused-by-folder"
            else if (count of hits) > 1 then
                return "several-terminals-in-that-folder"
            end if
        end if
    end tell
    return "not-found"
end run
'''

_LIST = r'''
on run argv
    if application "Ghostty" is not running then return "ghostty-not-running"
    set out to ""
    tell application "Ghostty"
        repeat with t in every terminal
            set out to out & (tty of t) & tab & (pid of t) & linefeed
        end repeat
    end tell
    return out
end run
'''

NOT_ALLOWED = ("macOS hasn't allowed this to control Ghostty. Allow it in System "
               "Settings > Privacy & Security > Automation.")


def _run(script, *args, timeout=10):
    """Run AppleScript with arguments. Returns (ok, text)."""
    try:
        p = subprocess.run(["osascript", "-", *args], input=script, text=True,
                           capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "timed out (is a macOS permission dialog waiting?)"
    if p.returncode != 0:
        err = p.stderr.strip()
        if "-1743" in err or "Not authorized" in err:
            return False, NOT_ALLOWED
        return False, err or "osascript failed"
    return True, p.stdout.strip()


def focus(tty=None, cwd=None):
    """Bring the Ghostty terminal with this tty (or, failing that, the only
    one in this folder) to the front. Returns (ok, what happened)."""
    ok, out = _run(_FOCUS, tty or "", cwd or "")
    return ok and out.startswith("focused"), out


def list_terminals():
    """[(tty, pid), ...] for every Ghostty terminal, or raises RuntimeError."""
    ok, out = _run(_LIST)
    if not ok:
        raise RuntimeError(out)
    if out == "ghostty-not-running":
        raise RuntimeError("Ghostty isn't running")
    rows = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) == 2:
            rows.append((parts[0], parts[1]))
    return rows
