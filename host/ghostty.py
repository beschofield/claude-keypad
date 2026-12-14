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
    -- Inside Ghostty's tell block, `tab` means a Ghostty tab, so make the
    -- separator characters out here.
    set sep to character id 9
    set nl to character id 10
    set out to ""
    tell application "Ghostty"
        repeat with t in every terminal
            set out to out & (tty of t) & sep & (pid of t) & nl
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


def _ssh_conns(ssh_connection):
    """The Mac's `ssh` connections to the server a remote session came in
    through. Returns (client_port, [(pid, local_port)], None) or
    (None, None, why not)."""
    try:
        _cip, cport, sip, sport = ssh_connection.split()
    except (AttributeError, ValueError):
        return None, None, "no SSH details"
    host = "[%s]" % sip if ":" in sip else sip
    try:
        out = subprocess.run(["lsof", "-nP", "-a", "-i", "TCP@%s:%s" % (host, sport),
                              "-sTCP:ESTABLISHED", "-c", "ssh", "-Fpn"],
                             capture_output=True, text=True, timeout=5).stdout
    except Exception as e:
        return None, None, "lsof failed: %s" % e
    conns, pid = [], None             # [(pid, local_port)]
    for line in out.splitlines():
        if line.startswith("p"):
            pid = line[1:]
        elif line.startswith("n") and "->" in line and pid:
            local = line[1:].split("->")[0]
            conns.append((pid, local.rsplit(":", 1)[-1]))
    return cport, conns, None


def ssh_open(ssh_connection):
    """Is the exact `ssh` this remote session came in through still open?

    None if it can't be checked (no SSH details, lsof failed). If something
    like NAT changes the port the server sees, no connection ever matches and
    this is always False: only trust False after having seen True for it.
    """
    cport, conns, err = _ssh_conns(ssh_connection)
    if err:
        return None
    return any(port == cport for _, port in conns)


def tty_for_ssh(ssh_connection):
    """Find the Mac tty of the `ssh` that a remote session came in through.

    `ssh_connection` is the remote side's SSH_CONNECTION:
    "client_ip client_port server_ip server_port". Returns (tty or None, how).
    """
    cport, conns, err = _ssh_conns(ssh_connection)
    if err:
        return None, err
    sip, sport = ssh_connection.split()[2:]
    exact = [p for p, port in conns if port == cport]
    pids = sorted(set(p for p, _ in conns))
    if exact:
        pid, how = exact[0], "matched ssh by port"
    elif len(pids) == 1:
        pid, how = pids[0], "only one ssh to that server"
    elif not pids:
        return None, "no ssh to %s:%s on this Mac" % (sip, sport)
    else:
        return None, "%d ssh connections to that server and none matched" % len(pids)
    tty = subprocess.run(["ps", "-o", "tty=", "-p", pid], capture_output=True,
                         text=True, timeout=5).stdout.strip()
    if tty in ("", "??"):
        return None, "that ssh has no terminal"
    return "/dev/" + tty, how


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
