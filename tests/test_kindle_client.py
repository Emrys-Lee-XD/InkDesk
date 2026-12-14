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
