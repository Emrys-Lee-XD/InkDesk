"""Regression tests for deploy_kindle.sh safety (ID-01) and per-file shell checks (ID-06)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
DEPLOY_SH = REPO_ROOT / "scripts" / "deploy_kindle.sh"


def _make_fake_kindle(root: Path) -> Path:
    (root / "documents").mkdir(parents=True, exist_ok=True)
    (root / "extensions").mkdir(parents=True, exist_ok=True)
    (root / "extensions" / "KUAL.cfg").write_text('KUAL_sort_mode="123"\n', encoding="utf-8")
    return root


def test_deploy_rejects_unrelated_dirs_symlinks_and_non_inkdesk_folders(tmp_path: Path) -> None:
    # 1. Unrelated directory without Kindle markers
    unrelated = tmp_path / "not_a_kindle"
    (unrelated / "extensions" / "inkdesk").mkdir(parents=True)
    marker = unrelated / "extensions" / "inkdesk" / "keep.txt"
    marker.write_text("keep", encoding="utf-8")

    r1 = subprocess.run(["/bin/sh", str(DEPLOY_SH), str(unrelated)], capture_output=True, text=True, check=False)
    assert r1.returncode != 0
    assert marker.read_text(encoding="utf-8") == "keep"

    # 2. Symlink Kindle root
    real_k = _make_fake_kindle(tmp_path / "real_kindle")
    sym_k = tmp_path / "sym_kindle"
    sym_k.symlink_to(real_k)
    r2 = subprocess.run(["/bin/sh", str(DEPLOY_SH), str(sym_k)], capture_output=True, text=True, check=False)
    assert r2.returncode != 0
    assert not (real_k / "extensions" / "inkdesk").exists()

    # 3. Real Kindle root with unrelated directory named inkdesk
    foreign = real_k / "extensions" / "inkdesk"
    foreign.mkdir()
    foreign_marker = foreign / "important.txt"
    foreign_marker.write_text("do-not-delete", encoding="utf-8")
    r3 = subprocess.run(["/bin/sh", str(DEPLOY_SH), str(real_k)], capture_output=True, text=True, check=False)
    assert r3.returncode != 0
    assert foreign_marker.read_text(encoding="utf-8") == "do-not-delete"


def test_deploy_install_upgrade_preserves_cache_and_rejects_bad_last_script(tmp_path: Path) -> None:
    kindle = _make_fake_kindle(tmp_path / "kindle")
    other_ext = kindle / "extensions" / "unrelated"
    other_ext.mkdir()
    (other_ext / "stay.txt").write_text("intact", encoding="utf-8")

    # Fresh install
    r_ok = subprocess.run(["/bin/sh", str(DEPLOY_SH), str(kindle)], capture_output=True, text=True, check=False)
    assert r_ok.returncode == 0, r_ok.stderr
    assert (kindle / "extensions" / "inkdesk" / "config.xml").is_file()
    assert (other_ext / "stay.txt").read_text(encoding="utf-8") == "intact"

    # Simulate user cache & log
    cache_dir = kindle / "extensions" / "inkdesk" / "cache"
    cache_dir.mkdir(exist_ok=True)
    cached_png = cache_dir / "last_valid.png"
    cached_png.write_bytes(b"cached-png-data")

    # Upgrade preserves cache
    r_upg = subprocess.run(["/bin/sh", str(DEPLOY_SH), str(kindle)], capture_output=True, text=True, check=False)
    assert r_upg.returncode == 0, r_upg.stderr
    assert cached_png.read_bytes() == b"cached-png-data"

    # Isolated copy of repo with syntax error injected into the LAST script (worker.sh)
    bad_repo = tmp_path / "bad_repo"
    shutil.copytree(REPO_ROOT / "kindle", bad_repo / "kindle")
    shutil.copytree(REPO_ROOT / "scripts", bad_repo / "scripts")
    shutil.copytree(REPO_ROOT / "config", bad_repo / "config")
    (bad_repo / "kindle" / "inkdesk" / "bin" / "worker.sh").write_text("if true; then\n  echo broken\n", encoding="utf-8")

    r_bad_deploy = subprocess.run(
        ["/bin/sh", str(bad_repo / "scripts" / "deploy_kindle.sh"), str(kindle)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r_bad_deploy.returncode != 0
    # Existing valid installation and cache must remain intact
    assert cached_png.read_bytes() == b"cached-png-data"
    assert "if true; then\n  echo broken" not in (kindle / "extensions" / "inkdesk" / "bin" / "worker.sh").read_text(encoding="utf-8")

    r_bad_pkg = subprocess.run(
        ["/bin/sh", str(bad_repo / "scripts" / "package_release.sh"), "v0.0.0-test"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r_bad_pkg.returncode != 0


def test_deploy_escapes_special_tokens_and_preserves_device_settings(tmp_path: Path) -> None:
    import json

    repo = tmp_path / "repo"
    shutil.copytree(REPO_ROOT / "kindle", repo / "kindle")
    shutil.copytree(REPO_ROOT / "scripts", repo / "scripts")
    (repo / "config").mkdir()

    synth_read = "tok$100`id`_'\"\\end"
    synth_ctrl = "ctrl$HOME$1\"'end"
    (repo / "config" / "config.json").write_text(
        json.dumps(
            {
                "server": {
                    "host": "127.0.0.1",
                    "port": 8787,
                    "require_read_auth": True,
                    "read_token": synth_read,
                    "control_token": synth_ctrl,
                    "lan_ips": ["192.168.1.55"],
                }
            }
        ),
        encoding="utf-8",
    )

    kindle = _make_fake_kindle(tmp_path / "kindle")
    r1 = subprocess.run(["/bin/sh", str(repo / "scripts" / "deploy_kindle.sh"), str(kindle)], capture_output=True, text=True, check=False)
    assert r1.returncode == 0, r1.stderr
    # Tokens must never be printed to stdout/stderr
    assert synth_read not in r1.stdout and synth_read not in r1.stderr
    assert synth_ctrl not in r1.stdout and synth_ctrl not in r1.stderr

    deployed_cfg = kindle / "extensions" / "inkdesk" / "config.sh"
    res_vars = subprocess.run(
        ["/bin/sh", "-c", f". '{deployed_cfg}'; printf '%s\\n%s\\n%s\\n' \"$READ_TOKEN\" \"$CONTROL_TOKEN\" \"$WIFI_TIMEOUT\""],
        capture_output=True,
        text=True,
        check=True,
    )
    lines = res_vars.stdout.splitlines()
    assert lines[0] == synth_read
    assert lines[1] == synth_ctrl
    assert lines[2] == "25"

    # Customize device-side parameters and add a custom var, then upgrade
    txt = deployed_cfg.read_text(encoding="utf-8").replace("WIFI_TIMEOUT=25", "WIFI_TIMEOUT=42").replace("BATTERY_DEFAULT_SLEEP=3600", "BATTERY_DEFAULT_SLEEP=1800")
    txt += "\nCUSTOM_DEVICE_NOTE='desk-corner'\n"
    deployed_cfg.write_text(txt, encoding="utf-8")

    r2 = subprocess.run(["/bin/sh", str(repo / "scripts" / "deploy_kindle.sh"), str(kindle)], capture_output=True, text=True, check=False)
    assert r2.returncode == 0, r2.stderr

    res_vars2 = subprocess.run(
        ["/bin/sh", "-c", f". '{deployed_cfg}'; printf '%s\\n%s\\n%s\\n%s\\n' \"$WIFI_TIMEOUT\" \"$BATTERY_DEFAULT_SLEEP\" \"$CUSTOM_DEVICE_NOTE\" \"$READ_TOKEN\""],
        capture_output=True,
        text=True,
        check=True,
    )
    lines2 = res_vars2.stdout.splitlines()
    assert lines2 == ["42", "1800", "desk-corner", synth_read]


def test_all_repo_scripts_pass_syntax_checks() -> None:
    sh_scripts = [
        REPO_ROOT / "kindle" / "inkdesk" / "config.sh",
        *sorted((REPO_ROOT / "kindle" / "inkdesk" / "bin").glob("*.sh")),
        REPO_ROOT / "scripts" / "deploy_kindle.sh",
        REPO_ROOT / "scripts" / "package_release.sh",
    ]
    for script in sh_scripts:
        res = subprocess.run(["/bin/sh", "-n", str(script)], capture_output=True, text=True, check=False)
        assert res.returncode == 0, f"{script}: {res.stderr}"

    for bash_script in (REPO_ROOT / "scripts" / "install_launchd.sh", REPO_ROOT / "scripts" / "uninstall_launchd.sh"):
        res = subprocess.run(["bash", "-n", str(bash_script)], capture_output=True, text=True, check=False)
        assert res.returncode == 0, f"{bash_script}: {res.stderr}"
