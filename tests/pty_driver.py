#!/usr/bin/env python3
"""Pure-stdlib PTY driver with termios verification for interactive E2E tests.

Drives real interactive prompts (chezmoi init, sudo password prompts on /dev/tty,
interactive Zsh with ZLE) without external dependencies like pexpect or expect.
"""

from __future__ import annotations

import errno
import fcntl
import os
import pty
import re
import select
import signal
import struct
import subprocess
import termios
import time
from dataclasses import dataclass, field
from typing import Callable, Optional, Pattern, Sequence

ANSI_CSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
ANSI_OSC_RE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
ANSI_ESC_RE = re.compile(r"\x1b[@-Z\\-_]")


def strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences and carriage returns for deterministic matching."""
    text = ANSI_OSC_RE.sub("", text)
    text = ANSI_CSI_RE.sub("", text)
    text = ANSI_ESC_RE.sub("", text)
    return text.replace("\r", "")


class PtyError(AssertionError):
    """Raised when a PTY expectation, timeout, exit code, or termios check fails."""


@dataclass
class PromptRule:
    """Interactive prompt matching rule for PtySession.drive."""

    name: str
    pattern: Pattern[str]
    reply: Optional[str] = None
    max_matches: Optional[int] = 1
    required: bool = True
    check_cooked: bool = False
    allow_noecho: bool = False
    on_match: Optional[Callable[["PtySession", re.Match[str]], None]] = None
    matches: int = field(default=0, init=False)

    @classmethod
    def compile(
        cls,
        name: str,
        regex: str,
        reply: Optional[str] = None,
        *,
        max_matches: Optional[int] = 1,
        required: bool = True,
        check_cooked: bool = False,
        allow_noecho: bool = False,
        on_match: Optional[Callable[["PtySession", re.Match[str]], None]] = None,
    ) -> "PromptRule":
        return cls(
            name=name,
            pattern=re.compile(regex),
            reply=reply,
            max_matches=max_matches,
            required=required,
            check_cooked=check_cooked,
            allow_noecho=allow_noecho,
            on_match=on_match,
        )


def _set_winsize(fd: int, rows: int = 40, cols: int = 120) -> None:
    winsize = struct.pack("HHHH", rows, cols, 0, 0)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, winsize)


class PtySession:
    """Manages a child process attached to a real controlling PTY."""

    def __init__(
        self,
        cmd: Sequence[str],
        *,
        cwd: Optional[str] = None,
        env: Optional[dict[str, str]] = None,
        rows: int = 40,
        cols: int = 120,
        uid: Optional[int] = None,
        gid: Optional[int] = None,
        username: Optional[str] = None,
    ) -> None:
        self.cmd = list(cmd)
        self.master_fd, slave_fd = pty.openpty()
        _set_winsize(self.master_fd, rows=rows, cols=cols)
        if uid is not None and gid is not None:
            os.fchown(slave_fd, uid, gid)
            os.fchmod(slave_fd, 0o620)

        def _child_setup() -> None:
            os.setsid()
            fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)
            if uid is not None and gid is not None:
                if username is not None:
                    os.initgroups(username, gid)
                os.setgid(gid)
                os.setuid(uid)

        try:
            self.proc = subprocess.Popen(
                self.cmd,
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                cwd=cwd,
                env=env,
                close_fds=True,
                preexec_fn=_child_setup,
            )
        except Exception:
            os.close(self.master_fd)
            os.close(slave_fd)
            raise
        os.close(slave_fd)

        self._raw_chunks: list[str] = []
        self._clean_buf: str = ""
        self._cursor: int = 0
        self._eof: bool = False
        self._closed: bool = False

    @property
    def transcript(self) -> str:
        return "".join(self._raw_chunks)

    @property
    def clean_transcript(self) -> str:
        return self._clean_buf

    def _read_once(self, timeout: float) -> bool:
        """Read available bytes from master_fd. Returns False on EOF or timeout with no data."""
        if self._eof or self._closed:
            return False
        rlist, _, _ = select.select([self.master_fd], [], [], max(0.0, timeout))
        if not rlist:
            return False
        try:
            data = os.read(self.master_fd, 4096)
        except OSError as exc:
            if exc.errno == errno.EIO:
                self._eof = True
                return False
            raise
        if not data:
            self._eof = True
            return False
        text = data.decode("utf-8", errors="replace")
        self._raw_chunks.append(text)
        self._clean_buf += strip_ansi(text)
        return True

    def send(self, text: str) -> None:
        if self._closed:
            raise PtyError("Attempted to write to closed PtySession")
        os.write(self.master_fd, text.encode("utf-8"))

    def sendline(self, text: str = "", *, enter_delay: float = 0.08) -> None:
        # Send text and CR (\r) as separate writes so Bubbletea TUI prompts
        # process the text runes before receiving KeyEnter (instead of coalescing).
        if text:
            self.send(text)
            if enter_delay > 0:
                time.sleep(enter_delay)
        self.send("\r")

    def tty_flags(self) -> dict[str, bool]:
        attrs = termios.tcgetattr(self.master_fd)
        iflag, oflag, _cflag, lflag = attrs[0], attrs[1], attrs[2], attrs[3]
        return {
            "ICRNL": bool(iflag & termios.ICRNL),
            "OPOST": bool(oflag & termios.OPOST),
            "ISIG": bool(lflag & termios.ISIG),
            "ICANON": bool(lflag & termios.ICANON),
            "ECHO": bool(lflag & termios.ECHO),
        }

    def assert_tty_cooked(self, *, context: str = "", allow_noecho: bool = False) -> dict[str, bool]:
        """Assert PTY is not stuck in raw mode (catches Bubbletea raw-TTY leaks)."""
        flags = self.tty_flags()
        missing = [k for k in ("ICRNL", "OPOST", "ISIG") if not flags[k]]
        if not allow_noecho and not flags["ECHO"]:
            missing.append("ECHO")
        if missing:
            raise PtyError(
                f"TTY corrupted ({context}): missing flags {missing}; actual={flags}\n"
                f"--- Transcript ---\n{self.clean_transcript[-4000:]}"
            )
        return flags

    def expect(self, regex: str, *, timeout: float = 30.0) -> re.Match[str]:
        pattern = re.compile(regex)
        deadline = time.monotonic() + timeout
        while True:
            match = pattern.search(self._clean_buf, self._cursor)
            if match:
                self._cursor = match.end()
                return match
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise PtyError(
                    f"Timed out after {timeout:.1f}s waiting for /{regex}/\n"
                    f"--- Unread output ---\n{self._clean_buf[self._cursor:][-4000:]}\n"
                    f"--- Full clean transcript (tail) ---\n{self._clean_buf[-4000:]}"
                )
            if self._eof:
                raise PtyError(
                    f"EOF reached before matching /{regex}/\n"
                    f"--- Unread output ---\n{self._clean_buf[self._cursor:][-4000:]}\n"
                    f"--- Full clean transcript (tail) ---\n{self._clean_buf[-4000:]}"
                )
            self._read_once(min(0.2, remaining))

    def drive(
        self,
        rules: Sequence[PromptRule],
        *,
        timeout: float = 300.0,
        settle_delay: float = 0.05,
        check_final_tty: bool = True,
    ) -> int:
        """Drive interactive prompts until the child process exits and EOF is drained."""
        deadline = time.monotonic() + timeout
        last_tty_flags: Optional[dict[str, bool]] = None

        while True:
            matched_any = False
            for rule in rules:
                if rule.max_matches is not None and rule.matches >= rule.max_matches:
                    continue
                match = rule.pattern.search(self._clean_buf, self._cursor)
                if not match:
                    continue
                matched_any = True
                rule.matches += 1
                self._cursor = match.end()

                # Give the child a moment to finish setting termios (e.g., sudo disabling ECHO).
                if settle_delay > 0:
                    time.sleep(settle_delay)
                    while self._read_once(0.01):
                        pass

                if rule.check_cooked:
                    self.assert_tty_cooked(
                        context=f"prompt:{rule.name}",
                        allow_noecho=rule.allow_noecho,
                    )
                if rule.on_match is not None:
                    rule.on_match(self, match)
                if rule.reply is not None:
                    if rule.reply.endswith("\r") and len(rule.reply) > 1:
                        self.sendline(rule.reply[:-1])
                    else:
                        self.send(rule.reply)
                break

            if matched_any:
                continue

            if self.proc.poll() is not None:
                # Drain any remaining buffered output after exit.
                while self._read_once(0.05):
                    pass
                break

            try:
                last_tty_flags = self.tty_flags()
            except OSError:
                pass

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self.terminate()
                unmatched = [r.name for r in rules if r.required and r.matches == 0]
                raise PtyError(
                    f"Timed out after {timeout:.1f}s driving {self.cmd}.\n"
                    f"Unmatched required prompts: {unmatched}\n"
                    f"Last TTY flags: {last_tty_flags}\n"
                    f"--- Full clean transcript (tail) ---\n{self._clean_buf[-6000:]}"
                )
            self._read_once(min(0.15, remaining))

        rc = self.proc.wait(timeout=10)
        # Re-read TTY flags AFTER the child exits so temporary raw-mode relays
        # (e.g. Linux `sudo` with `Defaults use_pty`) have restored the outer PTY.
        final_tty_flags = last_tty_flags
        try:
            final_tty_flags = self.tty_flags()
        except OSError:
            pass
        if check_final_tty and final_tty_flags is not None:
            missing = [k for k in ("ICRNL", "OPOST", "ISIG") if not final_tty_flags[k]]
            if missing:
                raise PtyError(
                    f"Process left PTY corrupted on exit (missing {missing}, flags={final_tty_flags})\n"
                    f"--- Full clean transcript (tail) ---\n{self._clean_buf[-4000:]}"
                )

        missing_rules = [r.name for r in rules if r.required and r.matches == 0]
        if missing_rules:
            raise PtyError(
                f"Process exited with rc={rc}, but required prompts were never seen: {missing_rules}\n"
                f"--- Full clean transcript (tail) ---\n{self._clean_buf[-6000:]}"
            )
        return rc

    def terminate(self) -> None:
        if not self._closed:
            try:
                os.close(self.master_fd)
            except OSError:
                pass
            self._closed = True
        if self.proc.poll() is None:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                for action in (
                    lambda s=sig: os.killpg(self.proc.pid, s),
                    lambda s=sig: self.proc.send_signal(s),
                ):
                    try:
                        action()
                    except OSError:
                        pass
                try:
                    self.proc.wait(timeout=3)
                    return
                except subprocess.TimeoutExpired:
                    continue

    def close(self) -> None:
        self.terminate()

    def __enter__(self) -> "PtySession":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
