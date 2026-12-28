"""Offline acceptance checks for the built executable; never use a configured model."""

import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import traceback


def check(app):
    log = []
    result = 1
    try:
        with TemporaryDirectory(prefix="skillrebuild-") as temp:
            probe(app, Path(temp), log)
        result = 0
    except Exception:
        log.append(traceback.format_exc())
    details = "\n".join(log)
    if sys.stdout:
        print(details)
    Path("self-test.log").write_text(details, encoding="utf-8")
    return result


def probe(app, root, log):
    import httpx
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMessageBox
    from skillrebuild import paths

    paths.ROOT = root
    from . import history, jobs
    from .records import Details, SkillVersions
    from .window import Window
    from .dialogs import Confirm
    from skillrebuild import model_config, model_outputs, quiz_model

    if model_config.CONFIG_PATH.parent != root or model_outputs.OUTPUT.parent != root:
        raise RuntimeError("测试数据未隔离")
    log.append("Test directory isolated")
    errors = []

    def record_error(*exc):
        errors.append("".join(traceback.format_exception(*exc)))

    sys.excepthook = record_error

    def no_messages(*args):
        raise RuntimeError("Unexpected dialog " + str(args[1:]))

    QMessageBox.warning = QMessageBox.information = no_messages
    window = Window()
    window.show()
    app.processEvents()
    assert window.records.table.rowCount() == 0
    home = window.home
    assert home.mode == "pilot" and "offline" not in home.modes
    sent = []

    def respond(req):
        sent.append(req.url.host)
        payload = json.loads(req.content)["messages"][-1]["content"]
        count = re.search(r"请依次返回 (\d+) 个", payload)
        ids = [1] * int(count[1]) if count else [2]
        if "SKILL.md" in json.loads(req.content)["messages"][0]["content"]:
            ids = {"analysis": "仅供自检的差异记录", "skill": "课堂自检笔记 " + str(len(sent))}
        return httpx.Response(
            200, json={"model": "test-fixture", "choices": [{"message": {"content": json.dumps(ids)}}]}
        )

    def stub(config, secrets):
        return quiz_model.Classroom(config, secrets, transport=httpx.MockTransport(respond))

    jobs.Classroom = stub
    window.nav[1].click()
    window.models.fields["model"].setText("test-fixture")
    window.models.save_button.click()
    cfg = model_config.read_config()
    assert cfg["models"]["main"]["model"] == "test-fixture" and not sent
    window.nav[0].click()
    home.modes["full"].click()
    assert "1,296" in home.preview_text.text()
    home.modes["pilot"].click()
    assert "22" in home.preview_text.text()

    def choose(agree):
        d = app.activeModalWidget()
        if isinstance(d, Confirm):
            d.confirm.click() if agree else d.reject()
        else:
            errors.append("Missing confirmation")
            if d:
                d.reject()

    QTimer.singleShot(20, lambda: choose(False))
    home.execute.click()
    assert not sent
    QTimer.singleShot(20, lambda: choose(True))
    home.execute.click()
    app.processEvents()
    assert not errors, str(errors)
    assert len(sent) == 22 and window.records.table.rowCount() == 1, (len(sent), errors)
    model_batch = window.records.batches[0]
    assert model_batch.mode == "pilot" and model_batch.complete and len(history.curves(model_batch)) == 1
    home.plot.detail.click()
    app.processEvents()
    assert window.records.skill_button.isVisible()
    view = SkillVersions(window.records, model_batch)
    assert view.run.count() == 2 and view.round.count() == 2
    assert "课堂自检笔记" in view.candidate.toPlainText()
    assert view.candidate.toPlainText() == view.kept.toPlainText()
    view.previous.click()
    assert view.round.currentIndex() == 0
    view.close()
    assert len(list(model_batch.folder.rglob("SKILL.md"))) == 8
    dialog = Details(window.records, model_batch)
    assert dialog.table.rowCount() == 4
    dialog.query.setText("basic")
    assert dialog.table.rowCount() == 1
    dialog.close()
    log.append("4 generated candidates | version browser, snapshots and CSV details OK")
    from tools.export_records import export

    export(model_batch.folder, "TEST")
    assert len(list((model_batch.folder / "表格追加_TEST").glob("*.tsv"))) == 3
    log.append(
        "Model editor OK | cancel without requests OK | in-memory test pilot OK | local TSV export OK"
    )
    window.close()
    app.processEvents()
    if errors:
        raise RuntimeError(str(errors))
    log.append("PASS")
