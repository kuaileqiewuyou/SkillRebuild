"""Offline acceptance checks for the built executable; never use a configured model."""

import json
from pathlib import Path
import re
import secrets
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
    from PySide6.QtWidgets import QLineEdit, QMessageBox
    from skillrebuild import paths

    paths.ROOT = root
    from . import history, jobs
    from .records import Details, SkillVersions
    from .window import Window
    from .dialogs import Confirm
    from .activity import Example, LiveBoard
    from skillrebuild import credentials, model_config, model_outputs, quiz_model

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
    assert not home.more.isChecked() and not home.advanced.isVisible()
    assert not home.ready and not home.plot.isVisible()
    demo = Example(window)
    demo.show_step(3)
    assert demo.lesson.badge.text() == "采用"
    demo.switcher.setCurrentIndex(1)
    assert demo.lesson.badge.text() == "回退"
    assert demo.lesson.content[0] == demo.lesson.content[2] != demo.lesson.content[1]
    demo.close()
    log.append("No-network walkthrough: A adopted the change and B reverted it")
    sent = []

    def respond(req):
        sent.append(req.url.host)
        body = json.loads(req.content)
        assert set(body) == {"model", "stream", "messages"}
        payload = body["messages"][-1]["content"]
        count = re.search(r"请依次返回 (\d+) 个", payload)
        ids = [1] * int(count[1]) if count else [2]
        if "SKILL.md" in body["messages"][0]["content"]:
            ids = {"analysis": "仅供自检的差异记录", "skill": "课堂自检笔记 " + str(len(sent))}
        return httpx.Response(
            200, json={"model": "test-fixture", "choices": [{"message": {"content": json.dumps(ids)}}]}
        )

    def stub(config, secrets):
        return quiz_model.Classroom(config, secrets, transport=httpx.MockTransport(respond))

    jobs.Classroom = stub
    home.execute.click()
    assert window.models.isVisible() and not window.models.role_details.isVisible()
    assert set(window.models.fields) == {"base_url", "model", "api_key"}
    assert not window.models.is_dirty()
    window.models.fields["model"].setText("test-fixture")
    key = window.models.fields["api_key"]
    assert key.echoMode() == QLineEdit.EchoMode.Password and key.isVisible()
    assert not window.models.env_field.isVisible()
    token = "test-only-" + secrets.token_hex(14)
    key.setText(token)
    assert key.displayText() != token and window.models.is_dirty()
    assert window.models.save()
    saved = model_config.read_config()
    profile = saved["models"]["main"]
    try:
        assert "key_id" in profile and token not in model_config.CONFIG_PATH.read_text(encoding="utf-8")
        window.models._load()
        assert not key.text() and "已保存" in key.placeholderText()
        assert not window.models.is_dirty()

        def check_key(req):
            assert req.headers["Authorization"] == "Bearer " + token
            assert token.encode() not in req.content
            return httpx.Response(200, json={"choices": [{"message": {"content": "[2]"}}]})

        client = quiz_model.Classroom(saved, transport=httpx.MockTransport(check_key))
        try:
            assert client.check("original").ids == [2]
            assert client.check("review").ids == [2]
        finally:
            client.close()
        window.models.clear_key.click()
        assert window.models.is_dirty() and window.models.save()
        try:
            credentials.load(profile)
        except ValueError:
            pass
        else:
            raise RuntimeError("Test credential not removed")
    finally:
        credentials.remove(profile)
    log.append("Masked field, Windows test credential save/reload, mock authorization and deletion OK")
    cfg = model_config.read_config()
    assert set(cfg["models"]["main"]) == {"base_url", "model", "key_env"}
    assert cfg["models"]["main"]["model"] == "test-fixture" and not sent
    window.nav[0].click()
    home.modes["full"].click()
    assert "1,296" in home.preview_text.text()
    home.subject.setCurrentIndex(2)
    assert home.only_skill() == "flag" and "432" in home.preview_text.text()
    home.modes["pilot"].click()
    assert "22" in home.preview_text.text() and home.only_skill() is None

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
    observed = []
    deliver = LiveBoard.receive
    def watch(board, event):
        deliver(board, event)
        observed.append((event["kind"], board.finished_units, board.total_units))
    LiveBoard.receive = watch
    QTimer.singleShot(20, lambda: choose(True))
    try:
        home.execute.click()
    finally:
        LiveBoard.receive = deliver
    app.processEvents()
    assert not errors, str(errors)
    assert observed[0][0] == "target_start" and observed[-1] == ("score_done", 10, 10)
    assert sum(kind == "decision" for kind, *_ in observed) == 4
    assert home.plot.replay_button.isVisible()
    log.append("Live board received the four learning rounds and all six test scores")
    assert len(sent) == 22 and window.records.table.rowCount() == 1, (len(sent), errors)
    log.append("Model editor has 3 fields | all 22 mock requests omitted generation parameters")
    model_batch = window.records.batches[0]
    assert model_batch.mode == "pilot" and model_batch.complete and len(history.curves(model_batch)) == 1
    assert model_batch.protocol == "ocean-notes-v3"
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
    assert dialog.files.findText("配对比较") >= 0 and dialog.files.findText("留出分项") >= 0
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
