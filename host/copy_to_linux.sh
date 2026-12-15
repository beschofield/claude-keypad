#!/bin/sh
# Mac: put the host files on the clipboard as one paste-able command.
# Paste it into a shell on the Linux desktop (e.g. your SSH tab there) and it
# unpacks them into ~/code/claude-keypad/host. No scp, git or GitHub needed.
# Unpacked files get the time of the paste (tar -m), so `ls -l` there shows
# when the Linux copy was last updated.
#
#     sh host/copy_to_linux.sh            copy to the clipboard
#     sh host/copy_to_linux.sh --print    print it instead
set -e
cd "$(dirname "$0")"
D='~/code/claude-keypad/host'
{
  echo "mkdir -p $D && base64 -d <<'KEYPAD' | tar -xzmf - -C $D && echo \"keypad files copied to $D\""
  COPYFILE_DISABLE=1 tar --no-mac-metadata -czf - *.py | base64 -b 76
  echo KEYPAD
} > "${TMPDIR:-/tmp}/keypad-paste.txt"
if [ "$1" = "--print" ]; then
  cat "${TMPDIR:-/tmp}/keypad-paste.txt"
else
  pbcopy < "${TMPDIR:-/tmp}/keypad-paste.txt"
  echo "Copied $(wc -l < "${TMPDIR:-/tmp}/keypad-paste.txt" | tr -d ' ') lines. Paste into a shell on Linux."
fi
rm -f "${TMPDIR:-/tmp}/keypad-paste.txt"
