import json
from pathlib import Path

import pytest
import yaml
from PIL import Image

from vira import cli
from vira.config import load_config
from vira.discover import discover, mark_scanned
from vira.mailer import build_message
from vira.privacy import scan_text
from vira.report import build
from vira.store import Store


@pytest.fixture
def env(tmp_path, monkeypatch):
    roots = tmp_path / "projects"
    (roots / "ForestScene").mkdir(parents=True)
    (roots / "ForestScene" / "ForestScene.uproject").write_text("{}")
    (roots / "AcmeClientSite").mkdir()
    (roots / "AcmeClientSite" / "package.json").write_text("{}")
    (roots / "CarModel").mkdir()
    (roots / "CarModel" / "car.blend").write_bytes(b"BLENDER")
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(yaml.safe_dump({
        "gmail": {"address": "me@example.com"},
        "data_dir": str(tmp_path / "data"),
        "drive_folder": str(tmp_path / "drive" / "vira_nno_library"),
        "project_roots": [{"path": str(roots)}],
    }))
    monkeypatch.setenv("VIRA_CONFIG", str(cfg_file))
    monkeypatch.delenv("VIRA_UNATTENDED", raising=False)
    cfg = load_config()
    img = tmp_path / "render.png"
    Image.new("RGB", (2000, 1500), (40, 90, 160)).save(img)
    return cfg, Store(cfg), roots, img


def test_privacy_catches_sensitive_text():
    bad = [
        "قیمت پروژه ۲۰ میلیون تومان شد",
        "call me 0912 345 6789",
        "email: client@acme.com",
        "key sk-ant-abcdefghijklmnopqrstuvwx",
        "رمز: 1234",
        "دفتر در خیابان ولیعصر پلاک ۱۲",
        "file at D:\\Projects\\Acme",
        "see http://192.168.1.5/admin",
    ]
    for t in bad:
        assert scan_text(t), t
    assert not scan_text("نورپردازی غروب در یک جنگل مه‌آلود با Lumen")
    assert scan_text("کار برای Acme Corp", extra_terms=["acme"])


def test_discover_detects_kinds_and_pending(env):
    cfg, store, roots, _ = env
    scan = discover(cfg, store, update=False)
    kinds = {p["name"]: (p["kind"], p["status"]) for p in scan["new"]}
    assert kinds == {"ForestScene": ("unreal", "pending"), "AcmeClientSite": ("code", "pending"),
                     "CarModel": ("blender", "pending")}
    # pending projects are never marked as processed
    mark_scanned(store, scan)
    scan2 = discover(cfg, store, update=False)
    assert len(scan2["changed"]) == 3


def test_item_requires_public_project(env):
    cfg, store, roots, img = env
    discover(cfg, store, update=False)
    with pytest.raises(SystemExit):
        cli.main(["item", "new", "--project", str(roots / "AcmeClientSite"), "--title", "x"])


def _make_ready_item(store, roots, img, **extra):
    store.upsert_project(roots / "ForestScene", status="public", public_name="Forest Scene")
    it = store.create_item(roots / "ForestScene", "جنگل در غروب", story="نورپردازی غروب با Lumen.",
                           post_ideas=["کاروسل ۳ اسلاید"], caption="غروب در جنگل 🌲", **extra)
    store.add_media(it["id"], img, "final", "نمای اصلی")
    it = store.get_item(it["id"]); it["status"] = "ready"; store.save_item(it)
    return it


def test_build_report_excludes_private_and_paths(env):
    cfg, store, roots, img = env
    scan = discover(cfg, store, update=False)
    store.upsert_project(roots / "AcmeClientSite", status="private")
    good = _make_ready_item(store, roots, img)
    bad = _make_ready_item(store, roots, img)
    bad["story"] = "این برای AcmeClientSite بود"; store.save_item(bad)

    scan = discover(cfg, store, update=False)
    pkg = build(cfg, store, kind="archive", scan=scan)
    assert pkg.item_ids == [good["id"]]
    assert [i for i, _ in pkg.held] == [bad["id"]]
    raw = json.dumps(pkg.report, ensure_ascii=False)
    assert str(roots) not in raw and "AcmeClientSite" not in raw and "project_path" not in raw
    assert "پروژه‌ی خصوصی" in raw  # generic private-work line written by code
    assert pkg.report["items"][0]["drive_path"] == f"vira_nno_library/{good['id']}/"
    assert pkg.subject.startswith("[vira_nno Daily Report] ") and pkg.subject.endswith("Archive")
    # Drive copy happens only after approval
    assert not cfg.drive_folder.exists()
    pkg.copy_to_drive()
    assert (cfg.drive_folder / good["id"] / "item.json").exists()

    msg = build_message(cfg, pkg)
    names = [p.get_filename() for p in msg.iter_attachments()]
    assert names[0] == "report.json" and any(n.endswith(".jpg") for n in names)


def test_day_text_blocked(env):
    cfg, store, roots, img = env
    _make_ready_item(store, roots, img)
    store.set_day({"summary": "قرارداد جدید با مشتری بستیم به مبلغ ۵۰ میلیون تومان"})
    pkg = build(cfg, store)
    assert pkg.blocked


def test_unattended_cannot_send_or_decide(env, monkeypatch):
    cfg, store, roots, _ = env
    monkeypatch.setenv("VIRA_UNATTENDED", "1")
    with pytest.raises(SystemExit):
        cli.main(["send", "--no-preview"])
    with pytest.raises(SystemExit):
        cli.main(["project", "set", str(roots / "AcmeClientSite"), "--status", "public"])


def test_public_url_is_not_a_local_path():
    assert not scan_text("نمونه‌ی زنده: https://vira.example/work")
    assert scan_text("D:/Projects/x")


def test_capture_scripts_compile():
    import py_compile
    for f in ("blender_job.py", "unreal_job.py"):
        py_compile.compile(str(Path(__file__).parent.parent / "vira" / "capture" / f), doraise=True)


def test_test_mode_uses_sample_but_never_private(env):
    cfg, store, roots, img = env
    discover(cfg, store, update=False)
    pkg = build(cfg, store, test=True)
    assert pkg.item_ids == ["vn-sample-0001", "vn-sample-0002"] and pkg.subject.endswith("TEST")
    assert "آزمایشی" in pkg.text
    # a ready item from a non-public project is still held in test mode
    store.upsert_project(roots / "ForestScene", status="public")
    it = _make_ready_item(store, roots, img)
    store.upsert_project(roots / "ForestScene", status="private")
    pkg = build(cfg, store, test=True)
    assert it["id"] not in pkg.item_ids


def test_drive_delivery_for_duet(env, monkeypatch):
    from vira import nightly
    cfg, store, roots, img = env
    assert cfg.delivery == {"drive"}
    sent = []
    monkeypatch.setattr(nightly.mailer, "send", lambda *a: sent.append(a))
    it = _make_ready_item(store, roots, img)
    assert nightly.deliver(cfg, store, "archive", preview=False) == "sent"
    assert not sent  # no email in drive mode
    d = cfg.drive_folder
    idx = json.loads((d / "library_index.json").read_text(encoding="utf-8"))
    assert it["id"] in idx["items"]
    assert (d / it["id"] / "item.json").exists()
    assert list((d / "reports").glob("*_archive.md")) and (d / "README_FOR_DUET.md").exists()
    assert store.get_item(it["id"])["status"] == "sent"
    # test mode goes to _TEST only
    assert nightly.deliver(cfg, store, "daily", preview=False, test=True) == "sent"
    assert list((d / "_TEST" / "reports").glob("*.md"))
