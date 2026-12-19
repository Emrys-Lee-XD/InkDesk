"""Regression tests for Kindle POSIX sh client validation, caching, and auth (ID-03, ID-04)."""

from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import subprocess
from pathlib import Path

from PIL import Image


REPO_ROOT = Path(__file__).resolve().parents[1]
COMMON_SH = REPO_ROOT / "kindle" / "inkdesk" / "bin" / "common.sh"
NEXT_FRAME_SH = REPO_ROOT / "kindle" / "inkdesk" / "bin" / "next_frame.sh"


def _make_png(size: tuple[int, int] = (600, 800), mode: str = "L", val: int = 200) -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, val).save(buf, format="PNG")
    return buf.getvalue()


def _setup_mock_env(tmp_path: Path) -> dict[str, Path]:
    ext_dir = tmp_path / "ext"
    cache_dir = ext_dir / "cache"
    work_dir = tmp_path / "work"
    bin_dir = tmp_path / "mockbin"
    srv_dir = tmp_path / "srv"
    for d in (ext_dir, cache_dir, work_dir, bin_dir, srv_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Mock curl serving files from srv_dir and checking auth headers if expected_token file exists
    mock_curl = bin_dir / "curl"
    mock_curl.write_text(
        f"""#!/bin/sh
OUT=""
URL=""
HDR_READ=""
HDR_CTRL=""
METHOD="GET"
while [ $# -gt 0 ]; do
    case "$1" in
        -o) OUT="$2"; shift 2 ;;
        -X) METHOD="$2"; shift 2 ;;
        -H)
            case "$2" in
                X-InkDesk-Read-Token:*) HDR_READ="${{2#X-InkDesk-Read-Token: }}" ;;
                X-InkDesk-Token:*) HDR_CTRL="${{2#X-InkDesk-Token: }}" ;;
            esac
            shift 2 ;;
        --connect-timeout|--max-time) shift 2 ;;
        -*) shift ;;
        *) URL="$1"; shift ;;
    esac
done
printf '%s|%s|%s|%s\\n' "$METHOD" "$URL" "$HDR_READ" "$HDR_CTRL" >> "{srv_dir}/curl.log"
if [ "$METHOD" = "POST" ]; then
    if [ -f "{srv_dir}/expect_ctrl_token" ]; then
        EXP=$(cat "{srv_dir}/expect_ctrl_token")
        [ "$HDR_CTRL" = "$EXP" ] || exit 22
    fi
    exit 0
fi
if [ -f "{srv_dir}/expect_read_token" ]; then
    EXP=$(cat "{srv_dir}/expect_read_token")
    [ "$HDR_READ" = "$EXP" ] || exit 22
fi
case "$URL" in
    */v1/display/current.json) cp -f "{srv_dir}/current.json" "$OUT" ;;
    */v1/frames/*.png) cp -f "{srv_dir}/frame.png" "$OUT" ;;
    *) exit 22 ;;
esac
""",
        encoding="utf-8",
    )
    mock_curl.chmod(0o755)

    # Mock fbink recording invocations and failing if srv_dir/fail_fbink exists
    fbink = work_dir / "fbink"
    fbink.write_text(
        f"""#!/bin/sh
echo "$@" >> "{srv_dir}/fbink.log"
if [ -f "{srv_dir}/fail_fbink" ]; then
    exit 1
fi
exit 0
""",
        encoding="utf-8",
    )
    fbink.chmod(0o755)

    # Mock lipc-get-prop so ensure_wifi sees CONNECTED
    lipc = bin_dir / "lipc-get-prop"
    lipc.write_text("#!/bin/sh\necho CONNECTED\n", encoding="utf-8")
    lipc.chmod(0o755)

    return {
        "ext_dir": ext_dir,
        "cache_dir": cache_dir,
        "work_dir": work_dir,
        "bin_dir": bin_dir,
        "srv_dir": srv_dir,
        "fbink": fbink,
    }


def _run_common(env_dirs: dict[str, Path], cmd: str, extra_env: dict[str, str] | None = None, path_override: str | None = None) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["EXT_DIR"] = str(env_dirs["ext_dir"])
    env["CACHE_DIR"] = str(env_dirs["cache_dir"])
    env["CACHE_IMG"] = str(env_dirs["cache_dir"] / "last_valid.png")
    env["LAST_FRAME_FILE"] = str(env_dirs["cache_dir"] / "last_frame_id")
    env["LOG_FILE"] = str(env_dirs["ext_dir"] / "inkdesk.log")
    env["WORK_DIR"] = str(env_dirs["work_dir"])
    env["FBINK"] = str(env_dirs["fbink"])
    env["SERVER_BASES"] = "http://mock.local:8787"
    if path_override is not None:
        env["PATH"] = f"{env_dirs['bin_dir']}:{path_override}"
    else:
        env["PATH"] = f"{env_dirs['bin_dir']}:{env['PATH']}"
    if extra_env:
        env.update(extra_env)

    script = f". '{COMMON_SH}'\n{cmd}\n"
    return subprocess.run(["/bin/sh", "-c", script], env=env, capture_output=True, text=True, check=False)


def test_corrupt_truncated_bad_hash_and_missing_tools_preserve_cache(tmp_path: Path) -> None:
    dirs = _setup_mock_env(tmp_path)
    good_old = _make_png(val=180)
    (dirs["cache_dir"] / "last_valid.png").write_bytes(good_old)
    (dirs["cache_dir"] / "last_frame_id").write_text("old_frame\n", encoding="utf-8")

    # 1. Missing SHA-256 + 10-byte truncated PNG
    (dirs["srv_dir"] / "current.json").write_text(
        json.dumps({"frame_id": "bad_1", "image_url": "/v1/frames/bad_1.png", "next_poll_seconds": 60}),
        encoding="utf-8",
    )
    (dirs["srv_dir"] / "frame.png").write_bytes(b"\x89PNG123456")
    res = _run_common(dirs, "sync_once 0")
    assert res.returncode != 0
    assert (dirs["cache_dir"] / "last_valid.png").read_bytes() == good_old
    assert (dirs["cache_dir"] / "last_frame_id").read_text(encoding="utf-8").strip() == "old_frame"

    # 2. Truncated PNG even with matching SHA-256
    trunc = b"\x89PNG\r\n\x1a\n" + b"0" * 70
    (dirs["srv_dir"] / "frame.png").write_bytes(trunc)
    (dirs["srv_dir"] / "current.json").write_text(
        json.dumps(
            {
                "frame_id": "bad_trunc",
                "image_url": "/v1/frames/bad_trunc.png",
                "sha256": hashlib.sha256(trunc).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    assert _run_common(dirs, "sync_once 0").returncode != 0
    assert (dirs["cache_dir"] / "last_valid.png").read_bytes() == good_old

    # 3. Wrong PNG dimensions (100x100) with matching SHA-256
    small_png = _make_png(size=(100, 100), mode="L")
    (dirs["srv_dir"] / "frame.png").write_bytes(small_png)
    (dirs["srv_dir"] / "current.json").write_text(
        json.dumps(
            {
                "frame_id": "bad_size",
                "image_url": "/v1/frames/bad_size.png",
                "sha256": hashlib.sha256(small_png).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    assert _run_common(dirs, "sync_once 0").returncode != 0
    assert (dirs["cache_dir"] / "last_valid.png").read_bytes() == good_old

    # 4. Wrong SHA-256 for valid 600x800 PNG
    valid_png = _make_png(val=90)
    (dirs["srv_dir"] / "frame.png").write_bytes(valid_png)
    (dirs["srv_dir"] / "current.json").write_text(
        json.dumps(
            {
                "frame_id": "bad_sha",
                "image_url": "/v1/frames/bad_sha.png",
                "sha256": "0" * 64,
            }
        ),
        encoding="utf-8",
    )
    assert _run_common(dirs, "sync_once 0").returncode != 0
    assert (dirs["cache_dir"] / "last_valid.png").read_bytes() == good_old

    # 5. Missing SHA-256 tools on PATH -> must fail instead of skipping hash check
    no_sha_bin = tmp_path / "nosha"
    no_sha_bin.mkdir()
    for tool in ("sh", "cat", "rm", "cp", "mv", "mkdir", "chmod", "date", "wc", "tr", "sed", "head", "tail", "awk", "grep", "dd", "od", "printf"):
        for base in ("/bin", "/usr/bin"):
            cand = Path(base) / tool
            if cand.exists():
                (no_sha_bin / tool).symlink_to(cand)
                break
    (dirs["srv_dir"] / "current.json").write_text(
        json.dumps(
            {
                "frame_id": "good_no_tool",
                "image_url": "/v1/frames/good_no_tool.png",
                "sha256": hashlib.sha256(valid_png).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    assert _run_common(dirs, "sync_once 0", path_override=str(no_sha_bin)).returncode != 0
    assert (dirs["cache_dir"] / "last_valid.png").read_bytes() == good_old


def test_fbink_failure_and_cache_write_failure_retry_then_dedup(tmp_path: Path) -> None:
    dirs = _setup_mock_env(tmp_path)
    old_png = _make_png(val=210)
    (dirs["cache_dir"] / "last_valid.png").write_bytes(old_png)
    (dirs["cache_dir"] / "last_frame_id").write_text("old_id\n", encoding="utf-8")

    new_png = _make_png(val=140)
    new_sha = hashlib.sha256(new_png).hexdigest()
    (dirs["srv_dir"] / "frame.png").write_bytes(new_png)
    (dirs["srv_dir"] / "current.json").write_text(
        json.dumps({"frame_id": "new_id_1", "image_url": "/v1/frames/new_id_1.png", "sha256": new_sha}),
        encoding="utf-8",
    )

    # 1. FBInk failure -> cache untouched & last_frame_id stays old_id
    (dirs["srv_dir"] / "fail_fbink").write_text("1", encoding="utf-8")
    assert _run_common(dirs, "sync_once 0").returncode != 0
    assert (dirs["cache_dir"] / "last_valid.png").read_bytes() == old_png
    assert (dirs["cache_dir"] / "last_frame_id").read_text(encoding="utf-8").strip() == "old_id"

    # 2. Recover FBInk, but make cache_dir read-only -> last_frame_id still not advanced
    (dirs["srv_dir"] / "fail_fbink").unlink()
    dirs["cache_dir"].chmod(stat.S_IRUSR | stat.S_IXUSR)
    try:
        assert _run_common(dirs, "sync_once 0").returncode != 0
        assert (dirs["cache_dir"] / "last_frame_id").read_text(encoding="utf-8").strip() == "old_id"
    finally:
        dirs["cache_dir"].chmod(stat.S_IRWXU)

    # 3. Retry succeeds cleanly and updates atomic frame_<id>.png + last_frame_id
    assert _run_common(dirs, "sync_once 0").returncode == 0
    assert (dirs["cache_dir"] / "frame_new_id_1.png").read_bytes() == new_png
    assert (dirs["cache_dir"] / "last_frame_id").read_text(encoding="utf-8").strip() == "new_id_1"

    # 4. Subsequent poll with same frame_id skips download & fbink
    fb_before = len((dirs["srv_dir"] / "fbink.log").read_text(encoding="utf-8").splitlines())
    assert _run_common(dirs, "sync_once 0").returncode == 0
    fb_after = len((dirs["srv_dir"] / "fbink.log").read_text(encoding="utf-8").splitlines())
    assert fb_after == fb_before


def test_frame_id_write_failure_rolls_back_and_recovers_on_both_a_and_b(tmp_path: Path) -> None:
    # Helper to run A -> B (fail last_frame_id commit) -> target (A or B)
    for next_target in ("A", "B"):
        sub = tmp_path / f"flow_{next_target}"
        dirs = _setup_mock_env(sub)
        png_a = _make_png(val=200)
        png_b = _make_png(val=110)
        sha_a = hashlib.sha256(png_a).hexdigest()
        sha_b = hashlib.sha256(png_b).hexdigest()

        # Commit frame A cleanly
        (dirs["srv_dir"] / "frame.png").write_bytes(png_a)
        (dirs["srv_dir"] / "current.json").write_text(
            json.dumps({"frame_id": "frame_A", "image_url": "/v1/frames/frame_A.png", "sha256": sha_a}),
            encoding="utf-8",
        )
        assert _run_common(dirs, "sync_once 0").returncode == 0
        assert (dirs["cache_dir"] / "frame_frame_A.png").read_bytes() == png_a
        assert (dirs["cache_dir"] / "last_frame_id").read_text(encoding="utf-8").strip() == "frame_A"

        # Switch server to B, and force .last_frame_id.tmp creation to fail by making it a non-empty directory
        (dirs["srv_dir"] / "frame.png").write_bytes(png_b)
        (dirs["srv_dir"] / "current.json").write_text(
            json.dumps({"frame_id": "frame_B", "image_url": "/v1/frames/frame_B.png", "sha256": sha_b}),
            encoding="utf-8",
        )
        blocking_dir = dirs["cache_dir"] / ".last_frame_id.tmp"
        blocking_dir.mkdir()
        (blocking_dir / "lock").write_text("1", encoding="utf-8")

        assert _run_common(dirs, "sync_once 0").returncode != 0
        # Disk must remain consistent with A (frame_B rolled back, last_frame_id == frame_A)
        assert (dirs["cache_dir"] / "last_frame_id").read_text(encoding="utf-8").strip() == "frame_A"
        assert (dirs["cache_dir"] / "frame_frame_A.png").read_bytes() == png_a
        assert not (dirs["cache_dir"] / "frame_frame_B.png").exists()

        # Clear write fault and serve next_target (A or B)
        (blocking_dir / "lock").unlink()
        blocking_dir.rmdir()
        if next_target == "A":
            (dirs["srv_dir"] / "frame.png").write_bytes(png_a)
            (dirs["srv_dir"] / "current.json").write_text(
                json.dumps({"frame_id": "frame_A", "image_url": "/v1/frames/frame_A.png", "sha256": sha_a}),
                encoding="utf-8",
            )
            expected_id, expected_png = "frame_A", png_a
        else:
            expected_id, expected_png = "frame_B", png_b

        fb_before = len((dirs["srv_dir"] / "fbink.log").read_text(encoding="utf-8").splitlines())
        assert _run_common(dirs, "sync_once 0").returncode == 0
        fb_after = len((dirs["srv_dir"] / "fbink.log").read_text(encoding="utf-8").splitlines())
        # Must actually re-render because DESYNC_FLAG was set on write failure
        assert fb_after == fb_before + 1
        assert (dirs["cache_dir"] / "last_frame_id").read_text(encoding="utf-8").strip() == expected_id
        cached_file = _run_common(dirs, "get_cached_image_path").stdout.strip()
        assert Path(cached_file).read_bytes() == expected_png

        # Offline reboot simulation: wipe work_dir, server unreachable, sync_once 1 renders committed cache
        for item in dirs["work_dir"].iterdir():
            if item != dirs["fbink"]:
                item.unlink(missing_ok=True)
        (dirs["srv_dir"] / "current.json").unlink()
        fb_pre_reboot = len((dirs["srv_dir"] / "fbink.log").read_text(encoding="utf-8").splitlines())
        assert _run_common(dirs, "sync_once 1").returncode != 0
        fb_post_reboot = len((dirs["srv_dir"] / "fbink.log").read_text(encoding="utf-8").splitlines())
        assert fb_post_reboot == fb_pre_reboot + 1
        last_fb_line = (dirs["srv_dir"] / "fbink.log").read_text(encoding="utf-8").splitlines()[-1]
        assert f"frame_{expected_id}.png" in last_fb_line


def test_kindle_client_sends_auth_tokens_and_reports_401(tmp_path: Path) -> None:
    dirs = _setup_mock_env(tmp_path)
    png = _make_png(val=160)
    (dirs["srv_dir"] / "frame.png").write_bytes(png)
    (dirs["srv_dir"] / "current.json").write_text(
        json.dumps(
            {
                "frame_id": "auth_frame",
                "image_url": "/v1/frames/auth_frame.png",
                "sha256": hashlib.sha256(png).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    (dirs["srv_dir"] / "expect_read_token").write_text("rtok-1", encoding="utf-8")
    (dirs["srv_dir"] / "expect_ctrl_token").write_text("ctok-2", encoding="utf-8")

    # Configure ext_dir/config.sh + bin/common.sh for next_frame.sh
    (dirs["ext_dir"] / "bin").mkdir(exist_ok=True)
    (dirs["ext_dir"] / "bin" / "common.sh").write_text(COMMON_SH.read_text(encoding="utf-8"), encoding="utf-8")

    # Missing token -> fails cleanly
    (dirs["ext_dir"] / "config.sh").write_text(
        'SERVER_BASES="http://mock.local:8787"\nREAD_TOKEN=""\nCONTROL_TOKEN=""\n',
        encoding="utf-8",
    )
    env = os.environ.copy()
    env.update(
        {
            "EXT_DIR": str(dirs["ext_dir"]),
            "CACHE_DIR": str(dirs["cache_dir"]),
            "CACHE_IMG": str(dirs["cache_dir"] / "last_valid.png"),
            "LAST_FRAME_FILE": str(dirs["cache_dir"] / "last_frame_id"),
            "LOG_FILE": str(dirs["ext_dir"] / "inkdesk.log"),
            "WORK_DIR": str(dirs["work_dir"]),
            "FBINK": str(dirs["fbink"]),
            "PATH": f"{dirs['bin_dir']}:{env['PATH']}",
        }
    )
    fail_res = subprocess.run(["/bin/sh", str(NEXT_FRAME_SH)], env=env, capture_output=True, text=True, check=False)
    assert fail_res.returncode != 0
    assert "Control failed" in (dirs["srv_dir"] / "fbink.log").read_text(encoding="utf-8")

    # With valid tokens -> succeeds
    (dirs["ext_dir"] / "config.sh").write_text(
        'SERVER_BASES="http://mock.local:8787"\nREAD_TOKEN="rtok-1"\nCONTROL_TOKEN="ctok-2"\n',
        encoding="utf-8",
    )
    ok_res = subprocess.run(["/bin/sh", str(NEXT_FRAME_SH)], env=env, capture_output=True, text=True, check=False)
    assert ok_res.returncode == 0
    assert (dirs["cache_dir"] / "last_frame_id").read_text(encoding="utf-8").strip() == "auth_frame"
def test_battery_sleep_prefers_default_in_day_and_long_poll_at_night(tmp_path: Path) -> None:
    dirs = _setup_mock_env(tmp_path)
    png = _make_png()
    (dirs["srv_dir"] / "frame.png").write_bytes(png)
    (dirs["srv_dir"] / "current.json").write_text(
        json.dumps(
            {
                "frame_id": "night_frame",
                "image_url": "/v1/frames/night_frame.png",
                "sha256": hashlib.sha256(png).hexdigest(),
                "next_poll_seconds": 25200,
                "night_paused": True,
            }
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env.update(
        {
            "EXT_DIR": str(dirs["ext_dir"]),
            "CACHE_DIR": str(dirs["cache_dir"]),
            "CACHE_IMG": str(dirs["cache_dir"] / "last_valid.png"),
            "LAST_FRAME_FILE": str(dirs["cache_dir"] / "last_frame_id"),
            "LOG_FILE": str(dirs["ext_dir"] / "inkdesk.log"),
            "WORK_DIR": str(dirs["work_dir"]),
            "FBINK": str(dirs["fbink"]),
            "SERVER_BASES": "http://mock.local:8787",
            "PATH": f"{dirs['bin_dir']}:{env['PATH']}",
        }
    )

    script = f"""
    . "{COMMON_SH}"
    BATTERY_DEFAULT_SLEEP=3600 ACTIVE_NIGHT_PAUSED=false ACTIVE_POLL_SECONDS=300 compute_battery_sleep_seconds
    BATTERY_DEFAULT_SLEEP=1800 ACTIVE_NIGHT_PAUSED=false ACTIVE_POLL_SECONDS=60 compute_battery_sleep_seconds
    BATTERY_DEFAULT_SLEEP=3600 ACTIVE_NIGHT_PAUSED=true ACTIVE_POLL_SECONDS=25200 compute_battery_sleep_seconds
    BATTERY_DEFAULT_SLEEP=3600 ACTIVE_NIGHT_PAUSED=true ACTIVE_POLL_SECONDS=120 compute_battery_sleep_seconds
    sync_once 0
    printf '%s|%s|%s\n' "$ACTIVE_POLL_SECONDS" "$ACTIVE_NIGHT_PAUSED" "$(compute_battery_sleep_seconds)"
    """
    res = subprocess.run(["/bin/sh", "-c", script], env=env, capture_output=True, text=True, check=True)
    lines = [line.strip() for line in res.stdout.strip().splitlines() if line.strip()]
    assert lines[:4] == ["3600", "1800", "25200", "120"]
    assert lines[4] == "25200|true|25200"


WORKER_SH = REPO_ROOT / "kindle" / "inkdesk" / "bin" / "worker.sh"


def _pack_input_event(ev_type: int, ev_code: int, ev_value: int, bits: int = 32) -> bytes:
    import struct

    if bits == 64:
        return struct.pack("<QQHHI", 0, 0, ev_type, ev_code, ev_value & 0xFFFFFFFF)
    return struct.pack("<IIHHI", 0, 0, ev_type, ev_code, ev_value & 0xFFFFFFFF)


def _setup_worker_env(
    tmp_path: Path,
    *,
    bits: int = 32,
    touch_exit_taps: int = 3,
    curl_script: str | None = None,
    lipc_wait_script: str | None = None,
    powerd_state: str = "active",
    blanket_load: str = "screensaver",
    with_touch: bool = True,
    with_power: bool = True,
) -> dict[str, object]:
    import shutil

    dirs = _setup_mock_env(tmp_path)
    work_dir = dirs["work_dir"]
    bin_dir = dirs["bin_dir"]
    srv_dir = dirs["srv_dir"]
    in_dir = tmp_path / "dev_input"
    sys_in_dir = tmp_path / "sys_input"
    in_dir.mkdir(parents=True, exist_ok=True)
    sys_in_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(COMMON_SH, work_dir / "common.sh")
    shutil.copy2(WORKER_SH, work_dir / "worker.sh")
    (work_dir / "config.sh").write_text(
        "\n".join(
            [
                'SERVER_BASES="http://mock.local:8787"',
                'READ_TOKEN=""',
                'CONTROL_TOKEN=""',
                "FALLBACK_POLL_SECONDS=30",
                "BATTERY_DEFAULT_SLEEP=3600",
                "WIFI_TIMEOUT=2",
                "MAX_IMAGE_BYTES=2097152",
                f"TOUCH_EXIT_TAPS={touch_exit_taps}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # Create mock power FIFO + sysfs entry
    pwr_fifo: Path | None = None
    if with_power:
        pwr_fifo = in_dir / "event1"
        os.mkfifo(pwr_fifo)
        pwr_sys = sys_in_dir / "event1" / "device" / "capabilities"
        pwr_sys.mkdir(parents=True, exist_ok=True)
        (pwr_sys.parent / "name").write_text("bd7181x-pwrkey\n", encoding="utf-8")
        (pwr_sys / "key").write_text("100000 0 0 0\n" if bits == 32 else "10000000000000 0\n", encoding="utf-8")

    touch_fifo: Path | None = None
    if with_touch:
        touch_fifo = in_dir / "event0"
        os.mkfifo(touch_fifo)
        touch_sys = sys_in_dir / "event0" / "device" / "capabilities"
        touch_sys.mkdir(parents=True, exist_ok=True)
        (touch_sys.parent / "name").write_text("zforce2_touch\n", encoding="utf-8")
        (touch_sys / "key").write_text("400 0 0 0 0 0 0 0 0 0 0\n", encoding="utf-8")
        (touch_sys / "abs").write_text("260800000000003\n", encoding="utf-8")

    # Mock valid manifest + frame
    png = _make_png(val=180)
    (srv_dir / "frame.png").write_bytes(png)
    (srv_dir / "current.json").write_text(
        json.dumps(
            {
                "frame_id": "worker_frame",
                "image_url": "/v1/frames/worker_frame.png",
                "sha256": hashlib.sha256(png).hexdigest(),
                "next_poll_seconds": 30,
                "night_paused": False,
            }
        ),
        encoding="utf-8",
    )

    if curl_script is not None:
        (bin_dir / "curl").write_text(curl_script, encoding="utf-8")
        (bin_dir / "curl").chmod(0o755)

    for cmd_name, body in {
        "stop": f'echo "$@" >> "{srv_dir}/stop.log"\nexit 0\n',
        "start": f'echo "$@" >> "{srv_dir}/start.log"\nexit 0\n',
        "powerd_test": f'echo "$@" >> "{srv_dir}/powerd_test.log"\nexit 0\n',
        "lipc-set-prop": f'echo "$@" >> "{srv_dir}/lipc_set.log"\nexit 0\n',
        "lipc-get-prop": (
            'if [ "$2" = "cmState" ]; then\n'
            '    echo CONNECTED\n'
            'elif [ "$2" = "state" ]; then\n'
            f'    echo "{powerd_state}"\n'
            'elif [ "$1" = "com.lab126.blanket" ] && [ "$2" = "load" ]; then\n'
            f'    echo "{blanket_load}"\n'
            "else\n"
            '    echo ""\n'
            "fi\n"
        ),
        "lipc-wait-event": lipc_wait_script or (
            f'echo "$@" >> "{srv_dir}/lipc_wait.log"\n'
            "exec sleep 30\n"
        ),
    }.items():
        p = bin_dir / cmd_name
        p.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        p.chmod(0o755)

    env = os.environ.copy()
    env.update(
        {
            "EXT_DIR": str(dirs["ext_dir"]),
            "CACHE_DIR": str(dirs["cache_dir"]),
            "CACHE_IMG": str(dirs["cache_dir"] / "last_valid.png"),
            "LAST_FRAME_FILE": str(dirs["cache_dir"] / "last_frame_id"),
            "LOG_FILE": str(dirs["ext_dir"] / "inkdesk.log"),
            "WORK_DIR": str(work_dir),
            "FBINK": str(dirs["fbink"]),
            "INPUT_DEV_DIR": str(in_dir),
            "SYS_INPUT_DIR": str(sys_in_dir),
            "INPUT_BITS": str(bits),
            "GUI_STOP_DELAY": "0",
            "BATTERY_SETTLE_DELAY": "1",
            "SCREENSAVER_REPAINT_DELAY": "0",
            "PATH": f"{bin_dir}:{env['PATH']}",
        }
    )

    return {
        **dirs,
        "env": env,
        "pwr_fifo": pwr_fifo,
        "touch_fifo": touch_fifo,
        "in_dir": in_dir,
        "sys_in_dir": sys_in_dir,
    }


def _wait_for_log_substr(log_path: Path, needle: str, timeout: float = 5.0) -> str:
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if log_path.exists():
            txt = log_path.read_text(encoding="utf-8")
            if needle in txt:
                return txt
        time.sleep(0.05)
    txt = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
    raise AssertionError(f"Timed out waiting for {needle!r} in {log_path}; got:\n{txt}")


def test_detect_input_devices_and_key_power_capability(tmp_path: Path) -> None:
    dirs = _setup_mock_env(tmp_path)
    in_dir = tmp_path / "dev_input"
    sys_in_dir = tmp_path / "sys_input"
    in_dir.mkdir()
    sys_in_dir.mkdir()

    # event0: touchscreen (no KEY_POWER bit 116)
    (in_dir / "event0").write_bytes(b"")
    c0 = sys_in_dir / "event0" / "device" / "capabilities"
    c0.mkdir(parents=True)
    (c0.parent / "name").write_text("zforce2_touch\n", encoding="utf-8")
    (c0 / "key").write_text("400 0 0 0 0 0 0 0 0 0 0\n", encoding="utf-8")
    (c0 / "abs").write_text("260800000000003\n", encoding="utf-8")

    # event1: power button (32-bit KEY_POWER = 100000 in 4th word from right)
    (in_dir / "event1").write_bytes(b"")
    c1 = sys_in_dir / "event1" / "device" / "capabilities"
    c1.mkdir(parents=True)
    (c1.parent / "name").write_text("bd7181x_onkey\n", encoding="utf-8")
    (c1 / "key").write_text("100000 0 0 0\n", encoding="utf-8")

    # event2: hall sensor (must be ignored by both detectors)
    (in_dir / "event2").write_bytes(b"")
    c2 = sys_in_dir / "event2" / "device" / "capabilities"
    c2.mkdir(parents=True)
    (c2.parent / "name").write_text("heisenberg_hall\n", encoding="utf-8")
    (c2 / "key").write_text("0\n", encoding="utf-8")
    (c2 / "abs").write_text("1\n", encoding="utf-8")

    base_env = {"INPUT_DEV_DIR": str(in_dir), "SYS_INPUT_DIR": str(sys_in_dir)}

    res_caps = _run_common(
        dirs,
        """
        has_key_power_capability "100000 0 0 0" 32 && echo 32_exact=yes || echo 32_exact=no
        has_key_power_capability "100040 0 0 0" 32 && echo 32_mixed=yes || echo 32_mixed=no
        has_key_power_capability "400 0 0 0 0 0 0 0 0 0 0" 32 && echo 32_touch=yes || echo 32_touch=no
        has_key_power_capability "10000000000000 0" 64 && echo 64_exact=yes || echo 64_exact=no
        has_key_power_capability "20000000000000 0" 64 && echo 64_miss=yes || echo 64_miss=no
        """,
        extra_env=base_env,
    )
    assert res_caps.stdout.splitlines() == [
        "32_exact=yes",
        "32_mixed=yes",
        "32_touch=no",
        "64_exact=yes",
        "64_miss=no",
    ]

    res_devs = _run_common(
        dirs,
        'echo "PWR=$(detect_power_input_devices)"; echo "TCH=$(detect_touch_input_devices)"',
        extra_env={**base_env, "INPUT_BITS": "32"},
    )
    assert res_devs.stdout.splitlines() == [
        f"PWR={in_dir / 'event1'}",
        f"TCH={in_dir / 'event0'}",
    ]


def test_worker_plugged_exits_on_raw_power_key_even_when_lipc_silent(tmp_path: Path) -> None:
    setup = _setup_worker_env(tmp_path, bits=32)
    env = setup["env"]
    work_dir: Path = setup["work_dir"]
    srv_dir: Path = setup["srv_dir"]
    log_file: Path = setup["ext_dir"] / "inkdesk.log"
    pwr_fifo: Path = setup["pwr_fifo"]
    touch_fifo: Path = setup["touch_fifo"]

    proc = subprocess.Popen(["/bin/sh", str(work_dir / "worker.sh"), "plugged"], env=env)
    pwr_fd = os.open(pwr_fifo, os.O_RDWR)
    touch_fd = os.open(touch_fifo, os.O_RDWR)
    try:
        _wait_for_log_substr(log_file, "Exit watchers armed")
        _wait_for_log_substr(log_file, "Displayed frame=worker_frame")

        # Send a single 32-bit EV_KEY KEY_POWER press while lipc-wait-event stays completely silent
        os.write(pwr_fd, _pack_input_event(1, 116, 1, bits=32))
        rc = proc.wait(timeout=5)
        assert rc == 0

        start_lines = (srv_dir / "start.log").read_text(encoding="utf-8").splitlines()
        assert start_lines == ["lab126_gui"]
        lipc_set = (srv_dir / "lipc_set.log").read_text(encoding="utf-8")
        assert "preventScreenSaver 0" in lipc_set
        assert not (work_dir / "worker.pid").exists()
        assert "power_key:" in log_file.read_text(encoding="utf-8")
    finally:
        os.close(pwr_fd)
        os.close(touch_fd)
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


def test_worker_plugged_exits_on_triple_tap_and_ignores_single_tap(tmp_path: Path) -> None:
    import time

    setup = _setup_worker_env(tmp_path, bits=32, touch_exit_taps=3)
    env = setup["env"]
    work_dir: Path = setup["work_dir"]
    srv_dir: Path = setup["srv_dir"]
    log_file: Path = setup["ext_dir"] / "inkdesk.log"
    pwr_fifo: Path = setup["pwr_fifo"]
    touch_fifo: Path = setup["touch_fifo"]

    proc = subprocess.Popen(["/bin/sh", str(work_dir / "worker.sh"), "plugged"], env=env)
    pwr_fd = os.open(pwr_fifo, os.O_RDWR)
    touch_fd = os.open(touch_fifo, os.O_RDWR)
    try:
        _wait_for_log_substr(log_file, "Exit watchers armed")
        _wait_for_log_substr(log_file, "Displayed frame=worker_frame")

        # 1 tap (combined ABS_MT_TRACKING_ID + BTN_TOUCH) must NOT exit (tests debounce)
        os.write(
            touch_fd,
            _pack_input_event(3, 57, 1)
            + _pack_input_event(1, 330, 1)
            + _pack_input_event(3, 57, -1)
            + _pack_input_event(1, 330, 0),
        )
        time.sleep(0.5)
        assert proc.poll() is None

        # 2 more rapid taps -> reaches 3 taps within 5s -> exits cleanly
        for tid in (2, 3):
            os.write(
                touch_fd,
                _pack_input_event(3, 57, tid)
                + _pack_input_event(1, 330, 1)
                + _pack_input_event(3, 57, -1)
                + _pack_input_event(1, 330, 0),
            )
            time.sleep(0.1)

        rc = proc.wait(timeout=5)
        assert rc == 0
        start_lines = (srv_dir / "start.log").read_text(encoding="utf-8").splitlines()
        assert start_lines == ["lab126_gui"]
        assert "touch_taps:" in log_file.read_text(encoding="utf-8")
    finally:
        os.close(pwr_fd)
        os.close(touch_fd)
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


def test_worker_plugged_exits_immediately_during_slow_http_poll(tmp_path: Path) -> None:
    import time

    slow_curl = '#!/bin/sh\nsleep 30\nexit 28\n'
    setup = _setup_worker_env(tmp_path, bits=32, curl_script=slow_curl)
    env = setup["env"]
    work_dir: Path = setup["work_dir"]
    srv_dir: Path = setup["srv_dir"]
    log_file: Path = setup["ext_dir"] / "inkdesk.log"
    pwr_fifo: Path = setup["pwr_fifo"]
    touch_fifo: Path = setup["touch_fifo"]

    proc = subprocess.Popen(["/bin/sh", str(work_dir / "worker.sh"), "plugged"], env=env)
    pwr_fd = os.open(pwr_fifo, os.O_RDWR)
    touch_fd = os.open(touch_fifo, os.O_RDWR)
    try:
        _wait_for_log_substr(log_file, "Exit watchers armed")
        # Wait until curl PID is registered as active child
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and not (work_dir / "active_child.pid").exists():
            time.sleep(0.05)
        assert (work_dir / "active_child.pid").exists()

        t0 = time.monotonic()
        os.write(pwr_fd, _pack_input_event(1, 116, 1, bits=32))
        rc = proc.wait(timeout=5)
        elapsed = time.monotonic() - t0
        assert rc == 0
        assert elapsed < 4.0
        assert (srv_dir / "start.log").read_text(encoding="utf-8").splitlines() == ["lab126_gui"]
    finally:
        os.close(pwr_fd)
        os.close(touch_fd)
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


def test_worker_battery_exits_once_on_lipc_and_on_raw_power_key(tmp_path: Path) -> None:
    # Case A: outOfScreenSaver via LIPC -> start lab126_gui called EXACTLY once + wakes powerd if in screenSaver
    sub_a = tmp_path / "bat_lipc"
    lipc_emit = (
        f'echo "$@" >> "{sub_a / "srv" / "lipc_wait.log"}"\n'
        "sleep 1.5\n"
        'echo "outOfScreenSaver 1"\n'
        "sleep 5\n"
    )
    setup_a = _setup_worker_env(
        sub_a,
        bits=32,
        lipc_wait_script=lipc_emit,
        powerd_state="screenSaver",
    )
    log_a: Path = setup_a["ext_dir"] / "inkdesk.log"
    srv_a: Path = setup_a["srv_dir"]
    proc_a = subprocess.Popen(["/bin/sh", str(setup_a["work_dir"] / "worker.sh"), "battery"], env=setup_a["env"])
    pwr_fd_a = os.open(setup_a["pwr_fifo"], os.O_RDWR)
    try:
        rc = proc_a.wait(timeout=6)
        assert rc == 0
        assert "touch_devs=''" in log_a.read_text(encoding="utf-8")
        assert (srv_a / "start.log").read_text(encoding="utf-8").splitlines() == ["lab126_gui"]
        assert "powerButton 1" in (srv_a / "lipc_set.log").read_text(encoding="utf-8")
        assert (srv_a / "powerd_test.log").exists()
        # lipc-wait-event must have started before powerd_test -p
        assert (srv_a / "lipc_wait.log").exists()
    finally:
        os.close(pwr_fd_a)
        if proc_a.poll() is None:
            proc_a.kill()
            proc_a.wait(timeout=5)

    # Case B: LIPC completely silent -> raw KEY_POWER exits once
    sub_b = tmp_path / "bat_key"
    setup_b = _setup_worker_env(sub_b, bits=32, powerd_state="active")
    log_b: Path = setup_b["ext_dir"] / "inkdesk.log"
    srv_b: Path = setup_b["srv_dir"]
    proc_b = subprocess.Popen(["/bin/sh", str(setup_b["work_dir"] / "worker.sh"), "battery"], env=setup_b["env"])
    pwr_fd_b = os.open(setup_b["pwr_fifo"], os.O_RDWR)
    try:
        _wait_for_log_substr(log_b, "Exit watchers armed")
        _wait_for_log_substr(log_b, "Displayed frame=worker_frame")
        _wait_for_log_substr(srv_b / "lipc_wait.log", "com.lab126.powerd")
        os.write(pwr_fd_b, _pack_input_event(1, 116, 1, bits=32))
        rc = proc_b.wait(timeout=5)
        assert rc == 0
        assert "touch_devs=''" in log_b.read_text(encoding="utf-8")
        assert (srv_b / "start.log").read_text(encoding="utf-8").splitlines() == ["lab126_gui"]
        assert "power_key:" in log_b.read_text(encoding="utf-8")
    finally:
        os.close(pwr_fd_b)
        if proc_b.poll() is None:
            proc_b.kill()
            proc_b.wait(timeout=5)


def test_worker_battery_unloads_blanket_repaints_on_screensaver_and_restores_on_exit(tmp_path: Path) -> None:
    sub = tmp_path / "bat_blanket"
    lipc_emit = (
        f'echo "$@" >> "{sub / "srv" / "lipc_wait.log"}"\n'
        "sleep 0.4\n"
        'echo "goingToScreenSaver 2"\n'
        "sleep 0.4\n"
        'echo "readyToSuspend 5"\n'
        "sleep 0.4\n"
        'echo "outOfScreenSaver 1"\n'
        "sleep 5\n"
    )
    setup = _setup_worker_env(
        sub,
        bits=32,
        lipc_wait_script=lipc_emit,
        powerd_state="screenSaver",
        blanket_load="screensaver",
        with_touch=True,
        with_power=False,
    )
    log_file: Path = setup["ext_dir"] / "inkdesk.log"
    srv_dir: Path = setup["srv_dir"]
    touch_fd = os.open(setup["touch_fifo"], os.O_RDWR)
    proc = subprocess.Popen(["/bin/sh", str(setup["work_dir"] / "worker.sh"), "battery"], env=setup["env"])
    try:
        rc = proc.wait(timeout=6)
        assert rc == 0

        log_txt = log_file.read_text(encoding="utf-8")
        # Even with no dedicated power device, battery fallback must NOT open touch event0
        assert "power_devs=''" in log_txt
        assert "touch_devs=''" in log_txt
        assert "Unloaded blanket screensaver overlays" in log_txt
        assert "Entered screensaver; kept InkDesk artwork on display" in log_txt

        lipc_set_txt = (srv_dir / "lipc_set.log").read_text(encoding="utf-8")
        lipc_lines = lipc_set_txt.splitlines()
        for mod in ("screensaver", "ad_screensaver", "splash"):
            assert any(f"com.lab126.blanket unload {mod}" in line for line in lipc_lines)

        unload_idx = next(i for i, line in enumerate(lipc_lines) if "com.lab126.blanket unload screensaver" in line)
        prevent0_idx = next(i for i, line in enumerate(lipc_lines) if "preventScreenSaver 0" in line)
        defer10_idx = next(i for i, line in enumerate(lipc_lines) if "deferSuspend 10" in line)
        defer0_idx = next(i for i, line in enumerate(lipc_lines) if "deferSuspend 0" in line)
        rtc_idx = next(i for i, line in enumerate(lipc_lines) if "rtcWakeup" in line)
        reload_idx = next(i for i, line in enumerate(lipc_lines) if "com.lab126.blanket load screensaver" in line)

        assert unload_idx < prevent0_idx < defer10_idx < defer0_idx < rtc_idx < reload_idx

        # Initial frame render + screensaver repaint render + restore banner
        fb_lines = (srv_dir / "fbink.log").read_text(encoding="utf-8").splitlines()
        frame_renders = [line for line in fb_lines if "file=" in line and ".png" in line]
        assert len(frame_renders) >= 2
        assert any("Restoring Kindle UI..." in line for line in fb_lines)

        assert (srv_dir / "start.log").read_text(encoding="utf-8").splitlines() == ["lab126_gui"]
    finally:
        os.close(touch_fd)
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)

