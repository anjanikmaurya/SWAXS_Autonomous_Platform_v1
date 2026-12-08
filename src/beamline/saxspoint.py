"""
src/beamline/saxspoint.py: the Anton Paar SAXSpoint 700, TRIGGER ONLY.

Written against the vendor manual in manuals/SAXSpoint700/vendor_docs/:
"SAXSdrive Command Interface Description", Rev. 04 (SAXSdrive 2.02.280).

How the instrument is driven (manual p. 1 to 7)
-----------------------------------------------
* The OPERATOR builds and starts an Automatic Experiment (AE) in SAXSdrive whose
  first sequence is a Trigger sequence, followed by the measurement sequences
  (exposure, frames, positions, temperature are all defined there, by the
  operator). Starting the AE starts a TCP server (default 192.168.100.1:12345).
* The control program connects and sends ASCII JSON messages
      {"NexusFilePostfix": "<postfix>", "Value": "<value>", "ExceptionText": ""}
  Values we may SEND: "start" (run the measurement sequences once; the postfix is
  appended to the data file names), "stop" (finish the current sequences, then
  stop the AE and close the connection; no status message comes back after it),
  "ping" (SAXSdrive answers "pong").
  Values we RECEIVE: "finished", "failed", "canceled", "pong".
* A trigger received while the measurement loop runs is not lost: the loop
  completes and the next one starts at once.
* Known issue (p. 7): the Trigger-sequence timeout does NOT reliably end the
  experiment, so this side keeps its own timeout.

Safety (why trigger only)
-------------------------
The platform sends exactly three values, ``ALLOWED_SEND``, through one method
that refuses anything else. It never moves a motor, changes the source, vacuum,
detector, slits or beam stop, and never sets a temperature: everything physical
is in the operator's Automatic Experiment. The pysaxsdrive package (external
commands, beta) is deliberately NOT used.

Two classes:
  SaxsdriveSim     a simulated SAXSdrive Command Interface (a real TCP server on
                   localhost), for Simulation mode and the tests
  SaxspointDriver  the trigger-only client, behind the BeamlineDriver interface

Not wired into the reactor yet (November 2026): instrument selection comes next.
"""
from __future__ import annotations

import json
import logging
import re
import socket
import threading
import time
from pathlib import Path

from .driver import BeamlineDriver

log = logging.getLogger(__name__)

#: the ONLY values the platform ever sends (manual p. 2)
ALLOWED_SEND = ("ping", "start", "stop")
#: values SAXSdrive sends back (manual p. 2)
TERMINAL = ("finished", "failed", "canceled")
#: file-name characters only (manual p. 2); the manual recommends at most 12
POSTFIX_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")
POSTFIX_MAX = 64
POSTFIX_RECOMMENDED = 12

DEFAULTS = {
    "host": "192.168.100.1",      # the SAXSpoint PC (manual p. 1, 4)
    "port": 12345,
    "connect_timeout_s": 5.0,
    "expected_measure_s": 300.0,  # how long the operator's measurement sequences take
    "measure_margin_s": 120.0,    # our own timeout = expected + margin (manual p. 7)
    "sample_tag": "sample",
    "bkg_tag": "bkg",
}


class SaxspointError(RuntimeError):
    """SAXSdrive reported failed / canceled, or the link broke."""


class SaxspointTimeout(SaxspointError):
    """No answer within our own timeout (SAXSdrive's own is unreliable)."""


class SaxspointRefused(SaxspointError):
    """The platform refused to send something (not on the allow-list, bad postfix)."""


def message(value: str, postfix: str = "", exception: str = "") -> bytes:
    """One Command Interface message, ASCII JSON (manual p. 2)."""
    return json.dumps({"NexusFilePostfix": postfix, "Value": value,
                       "ExceptionText": exception}).encode("ascii")


class JsonStream:
    """Split a TCP byte stream into JSON objects. The manual's messages carry no
    delimiter (the demo sends the bare JSON text), so objects are cut at the
    closing brace that balances the first one, ignoring braces inside strings."""

    def __init__(self) -> None:
        self._buf = ""

    def feed(self, data: bytes) -> list[dict]:
        self._buf += data.decode("ascii", errors="replace")
        if "{" not in self._buf:
            self._buf = ""                         # nothing that could become a message (RX7)
        elif len(self._buf) > 1_000_000:
            self._buf = self._buf[self._buf.rfind("{"):]
        out, depth, start, in_str, esc = [], 0, None, False, False
        i = 0
        while i < len(self._buf):
            ch = self._buf[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                if depth == 0:
                    start = i
                depth += 1
            elif ch == "}" and depth:
                depth -= 1
                if depth == 0 and start is not None:
                    try:
                        out.append(json.loads(self._buf[start:i + 1]))
                    except ValueError:
                        pass
                    self._buf = self._buf[i + 1:]
                    i, start = -1, None
            i += 1
        return out


# ══ the simulated SAXSdrive ═════════════════════════════════════════════════════
class SaxsdriveSim:
    """A simulated SAXSdrive Command Interface, faithful to the manual.

    Operator actions are methods: ``operator_start_experiment()`` (start the AE,
    which opens the server), ``operator_stop()`` (the stop button: "canceled").
    ``inject_failure(text)`` makes the next measurement end "failed".
    ``trigger_timeout_s`` reproduces the known issue: it expires, and the
    experiment nevertheless keeps waiting in the Trigger sequence."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0, measure_s: float = 2.0,
                 delay_s: float = 0.0, trigger_timeout_s: float | None = None,
                 data_dir: str | Path | None = None, experiment: str = "AutoRun") -> None:
        self.host, self._port = host, int(port)
        self.measure_s, self.delay_s = float(measure_s), float(delay_s)
        self.trigger_timeout_s = trigger_timeout_s
        self.data_dir = Path(data_dir) if data_dir else None
        self.experiment = experiment
        self.state = "stopped"          # stopped | waiting_trigger | measuring
        self.received: list[dict] = []  # every message, in order (for audits/tests)
        self.measurements: list[dict] = []
        self.timeout_expired = False
        self._srv: socket.socket | None = None
        self._conn: socket.socket | None = None
        self._lock = threading.RLock()
        self._pending: list[str] = []
        self._stop_requested = False
        self._fail_next: str | None = None
        self._waiting_since = 0.0
        self._threads: list[threading.Thread] = []

    @property
    def port(self) -> int:
        return self._srv.getsockname()[1] if self._srv else self._port

    # -- operator ------------------------------------------------------------
    def operator_start_experiment(self) -> None:
        """Press Start on the Automatic Experiment: the server opens (manual p. 5)."""
        with self._lock:
            if self.state != "stopped":
                return
            self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._srv.bind((self.host, self._port))
            self._srv.listen(1)
            self.state, self._stop_requested = "waiting_trigger", False
            self._waiting_since, self.timeout_expired = time.time(), False
        self._spawn(self._accept_loop)

    def operator_stop(self) -> None:
        """The stop button: the client receives "canceled" (manual p. 2)."""
        self._send_client("canceled", self._current_postfix(), "canceled")
        self._shutdown()

    def inject_failure(self, text: str = "simulated exception") -> None:
        self._fail_next = text

    # -- server internals ----------------------------------------------------
    def _spawn(self, fn, *a) -> None:
        t = threading.Thread(target=fn, args=a, daemon=True)
        t.start()
        self._threads = [x for x in self._threads if x.is_alive()] + [t]
        for lst in (self.received, self.measurements):
            if len(lst) > 1000:
                del lst[:-500]

    def _current_postfix(self) -> str:
        return self.measurements[-1]["postfix"] if self.measurements and \
            self.measurements[-1].get("ended") is None else ""

    def _accept_loop(self) -> None:
        while True:
            srv = self._srv
            if srv is None:
                return
            try:
                srv.settimeout(0.2)
                conn, _ = srv.accept()
            except socket.timeout:
                self._check_trigger_timeout()
                continue
            except OSError:
                return
            with self._lock:
                if self._conn is not None:          # one client at a time
                    conn.close()
                    continue
                self._conn = conn
            self._spawn(self._client_loop, conn)

    def _check_trigger_timeout(self) -> None:
        t = self.trigger_timeout_s
        if (t and self.state == "waiting_trigger" and not self.timeout_expired
                and time.time() - self._waiting_since > t):
            self.timeout_expired = True             # known issue: does NOT stop

    def _client_loop(self, conn: socket.socket) -> None:
        js = JsonStream()
        conn.settimeout(0.2)
        while True:
            try:
                data = conn.recv(4096)
            except socket.timeout:
                if self._srv is None:
                    return
                continue
            except OSError:
                break
            if not data:
                break
            for msg in js.feed(data):
                self.received.append(msg)
                self._handle(msg)
        with self._lock:
            if self._conn is conn:
                self._conn = None

    def _handle(self, msg: dict) -> None:
        value, postfix = str(msg.get("Value", "")), str(msg.get("NexusFilePostfix", ""))
        if value == "ping":
            self._send_client("pong", postfix)
        elif value == "start":
            with self._lock:
                if self.state == "measuring":
                    self._pending.append(postfix)   # loop completes, then runs again
                    return
                self.state = "measuring"
            self._spawn(self._measure, postfix)
        elif value == "stop":
            with self._lock:
                self._stop_requested = True
                measuring = self.state == "measuring"
            if not measuring:
                self._shutdown()                    # no status message after stop

    def _measure(self, postfix: str) -> None:
        while True:
            m = {"postfix": postfix, "started": time.time(), "ended": None, "file": None}
            self.measurements.append(m)
            time.sleep(self.delay_s + self.measure_s)
            m["ended"] = time.time()
            if self._srv is None:                   # operator pressed stop meanwhile
                return
            if self._fail_next is not None:
                text, self._fail_next = self._fail_next, None
                self._send_client("failed", postfix, text)
                self._shutdown()
                return
            m["file"] = self._write_file(postfix)
            with self._lock:
                stop = self._stop_requested
            if not stop:
                self._send_client("finished", postfix)
            with self._lock:
                nxt = self._pending.pop(0) if (self._pending and not stop) else None
                if nxt is None:
                    self.state = "waiting_trigger"
                    self._waiting_since = time.time()
            if nxt is None:
                break
            postfix = nxt
        if stop:
            self._shutdown()

    def _write_file(self, postfix: str) -> str | None:
        """A clearly simulated stand-in for the NeXus file SAXSdrive writes."""
        if not self.data_dir:
            return None
        self.data_dir.mkdir(parents=True, exist_ok=True)
        p = self.data_dir / f"{self.experiment}_{len(self.measurements):03d}_{postfix}.sim.json"
        p.write_text(json.dumps({"simulated": True, "instrument": "SAXSpoint 700 (simulated)",
                                 "NexusFilePostfix": postfix,
                                 "measure_s": self.measure_s}, indent=1), encoding="utf-8")
        return str(p)

    def _send_client(self, value: str, postfix: str = "", exception: str = "") -> None:
        with self._lock:
            conn = self._conn
        if conn is None:
            return
        try:
            conn.sendall(message(value, postfix, exception))
        except OSError:
            pass

    def _shutdown(self) -> None:
        """AE stopped: server and connection close (manual p. 7)."""
        with self._lock:
            srv, conn = self._srv, self._conn
            self._srv, self._conn = None, None
            self.state, self._pending = "stopped", []
        for s in (conn, srv):
            try:
                if s is not None:
                    s.close()
            except OSError:
                pass

    def close(self) -> None:
        self._shutdown()


# ══ the trigger-only client ═════════════════════════════════════════════════════
class SaxspointDriver(BeamlineDriver):
    """SAXSpoint 700 behind the BeamlineDriver interface, trigger only."""

    def __init__(self, cfg: dict | None = None) -> None:
        super().__init__(cfg or {})
        self.sp = {**DEFAULTS, **((cfg or {}).get("saxspoint") or {})}
        self._sock: socket.socket | None = None
        self._stream = JsonStream()
        self._inbox: list[dict] = []
        self.sent: list[str] = []          # every value sent, for the audit trail
        self.last_result: dict | None = None
        self.last_files: list[str] = []
        self._busy = False
        # where SAXSdrive's files come from: a local folder (platform on the
        # SAXSpoint PC) or SFTP (another PC); see saxspoint_transfer.py
        self.transfer = None
        self.sim = None                        # set by make_saxspoint in Simulation
        tcfg = (cfg or {}).get("transfer") or {}
        self._tcfg = dict(tcfg)                # kept so the copy can follow a project set later
        if tcfg.get("dest_dir"):
            from .saxspoint_transfer import DataTransfer          # noqa: PLC0415
            self.transfer = DataTransfer(tcfg)

    # -- the one way out -----------------------------------------------------
    def _send(self, value: str, postfix: str = "") -> None:
        if value not in ALLOWED_SEND:
            raise SaxspointRefused(f"{value!r} is not on the allow-list {ALLOWED_SEND}")
        if postfix and not POSTFIX_RE.match(postfix):
            raise SaxspointRefused(f"postfix {postfix!r}: file-name characters only, at most 64")
        if self._sock is None:
            raise SaxspointError("not connected to SAXSdrive")
        self._sock.sendall(message(value, postfix))
        self.sent.append(value)
        if len(self.sent) > 1000:                  # bounded over days (RX7)
            del self.sent[:-500]

    def _connect(self) -> None:
        if self._sock is not None:
            return
        try:
            s = socket.create_connection((self.sp["host"], int(self.sp["port"])),
                                         timeout=float(self.sp["connect_timeout_s"]))
        except OSError as exc:
            raise SaxspointError(
                f"cannot reach SAXSdrive at {self.sp['host']}:{self.sp['port']} ({exc}). "
                "The operator must start the Automatic Experiment (Trigger sequence first) "
                "before the platform can connect.") from exc
        self._sock, self._stream, self._inbox = s, JsonStream(), []

    def _drop(self) -> None:
        s, self._sock = self._sock, None
        try:
            if s is not None:
                s.close()
        except OSError:
            pass

    def _recv_until(self, values: tuple, timeout: float, postfix: str | None = None) -> dict:
        """The first message with one of ``values`` (and, for a measurement, the
        postfix we sent: an earlier shot's late answer must never close this one,
        audit RX1). Answers for another postfix are dropped and logged."""
        deadline = time.time() + timeout
        while True:
            for i, m in enumerate(list(self._inbox)):
                if m.get("Value") in values:
                    if postfix is not None and m.get("Value") in TERMINAL \
                            and str(m.get("NexusFilePostfix", "")) != postfix:
                        self._inbox.remove(m)
                        log.warning("SAXSdrive: ignored a late %r for %r while waiting for %r",
                                    m.get("Value"), m.get("NexusFilePostfix"), postfix)
                        continue
                    self._inbox.remove(m)
                    return m
            left = deadline - time.time()
            if left <= 0:
                raise SaxspointTimeout(f"no {'/'.join(values)} from SAXSdrive within {timeout:g}s")
            self._sock.settimeout(min(left, 0.5))
            try:
                data = self._sock.recv(4096)
            except socket.timeout:
                continue
            except OSError as exc:
                self._drop()
                raise SaxspointError(f"connection to SAXSdrive lost ({exc})") from exc
            if not data:
                self._drop()
                raise SaxspointError("SAXSdrive closed the connection (experiment stopped?)")
            self._inbox.extend(self._stream.feed(data))

    # -- public, besides the BeamlineDriver interface ------------------------
    def ping(self, timeout: float = 5.0, busy_ok: bool = False):
        """Read-only connection test: "ping" → "pong" (manual p. 2). With
        ``busy_ok`` it returns None at once when a measurement holds the link,
        instead of waiting for it (audit RX6)."""
        if busy_ok:
            if not self._lock.acquire(timeout=0.2):
                return None
            self._lock.release()
        with self._lock:
            try:
                self._connect()
                self._send("ping")
                self._recv_until(("pong",), timeout)
                return True
            except SaxspointError as exc:
                log.warning("SAXSpoint ping failed: %s", exc)
                self._drop()
                return False

    def stop_experiment(self) -> None:
        """Send "stop": the current sequences finish, then SAXSdrive stops the AE
        and closes the link; the operator must restart the AE (manual p. 7)."""
        with self._lock:
            if self._sock is None:
                return
            try:
                self._send("stop")
            finally:
                self._drop()

    def collect_expected_s(self) -> float:
        """How long the operator's measurement takes (not exposure × frames:
        those are set in SAXSdrive, not here)."""
        return float(self.sp["expected_measure_s"]) if self._collecting else 0.0

    def set_project_root(self, path: str) -> None:
        """The copied files follow the project's 2D folder (src/reactor/instruments.project_2d)."""
        if not path:
            return
        from src.reactor.instruments import project_2d        # noqa: PLC0415
        dest = project_2d(path)
        try:
            if self.transfer is not None:
                self.transfer.set_dest(dest)
            elif self._tcfg.get("source_dir"):
                from .saxspoint_transfer import DataTransfer  # noqa: PLC0415
                self.transfer = DataTransfer({**self._tcfg, "dest_dir": dest})
        except Exception as exc:                              # noqa: BLE001
            log.warning("SAXSpoint copy destination not set: %s", exc)

    def status(self) -> dict:
        """For the reactor page: connection, last answer, where data go."""
        sim = getattr(self, "sim", None)
        return {"host": self.sp["host"], "port": int(self.sp["port"]),
                "connected": self._sock is not None, "busy": self._busy,
                "simulated": sim is not None,
                "experiment": (sim.state if sim is not None else None),
                "last": dict(self.last_result) if self.last_result else None,
                "last_files": list(self.last_files), "sent": len(self.sent),
                "expected_measure_s": float(self.sp["expected_measure_s"]),
                "measure_margin_s": float(self.sp["measure_margin_s"]),
                "transfer": (self.transfer.describe() if self.transfer is not None else None),
                "transfer_mode": (self.transfer.mode if self.transfer is not None else None),
                # what is saved, so the page can show it (never the password; audit RU2)
                "settings": (getattr(self, "saved_settings", None) or
                             {"host": self.sp["host"], "port": int(self.sp["port"]),
                              **{k: self._tcfg.get(k) for k in ("mode", "source_dir", "username",
                                                                 "key_path", "arrive_timeout_s",
                                                                 "settle_s") if k in self._tcfg},
                              "sftp_host": self._tcfg.get("host", ""),
                              "sftp_port": self._tcfg.get("port", 22)})}

    def postfix_for(self, recipe_id: str, role: str) -> str:
        tag = self.sp["bkg_tag"] if role == "background" else self.sp["sample_tag"]
        return f"{recipe_id}_{tag}" if recipe_id else str(tag)

    # -- BeamlineDriver primitives -----------------------------------------
    def _do_take_control(self) -> None:
        self._connect()

    def _do_set_temperature(self, target_c: float) -> None:
        raise SaxspointRefused(
            "trigger-only SAXSpoint does not set temperatures: the Automatic Experiment "
            "holds its own, so use a separate heater controller (or none)")

    def _do_open_shutter(self) -> None:
        return None        # the Automatic Experiment opens and closes it

    def _do_close_shutter(self) -> None:
        return None

    def _do_read_state(self) -> dict:
        return {}          # no temperature / bstop / i0 through the trigger interface

    def _do_is_busy(self) -> bool:
        return self._busy

    def _do_collect(self, **params) -> None:
        # an explicit postfix (the trigger test tool), else the reactor's own
        # "<recipe_id>_<tag>" (the same name the beamline frames get), else ours
        postfix = str(params.get("postfix") or "") or str(params.get("sample") or "") or \
            self.postfix_for(str(params.get("recipe_id") or ""), str(params.get("role") or "sample"))
        if not POSTFIX_RE.match(postfix):
            raise SaxspointRefused(f"postfix {postfix!r}: file-name characters only, at most 64")
        if len(postfix) > POSTFIX_RECOMMENDED:
            log.warning("SAXSpoint postfix %r is longer than the %d characters the manual "
                        "recommends", postfix, POSTFIX_RECOMMENDED)
        wait = float(self.sp["expected_measure_s"]) + float(self.sp["measure_margin_s"])
        self._busy = True
        try:
            self._connect()
            self._inbox = [m for m in self._inbox if m.get("Value") not in TERMINAL]
            if self.transfer is not None:
                self.transfer.snapshot()          # files that exist BEFORE this shot (RX2)
            self._send("start", postfix)
            msg = self._recv_until(TERMINAL, wait, postfix=postfix)
        except SaxspointError:
            self._drop()
            raise
        finally:
            self._busy = False
        self.last_result = msg
        if msg.get("Value") != "finished":
            self._drop()                      # failed / canceled end the experiment
            raise SaxspointError(f"SAXSdrive: {msg.get('Value')} ({msg.get('ExceptionText') or 'no text'})"
                                 f" for {postfix}")
        # "finished" is only half of it: the data must arrive in the project
        self.last_files = []
        if self.transfer is not None:
            from .saxspoint_transfer import TransferError          # noqa: PLC0415
            self._busy = True
            try:
                self.last_files = [str(p) for p in self.transfer.wait_for(postfix)]
            except TransferError as exc:
                raise SaxspointError(f"SAXSdrive finished {postfix}, but its data did not "
                                     f"arrive: {exc}") from exc
            finally:
                self._busy = False

    def _do_close(self) -> None:
        self._drop()                          # never sends "stop" on its own
        if self.transfer is not None:
            self.transfer.close()
        sim = getattr(self, "sim", None)
        if sim is not None:                   # the simulated SAXSdrive goes with it
            sim.close()
