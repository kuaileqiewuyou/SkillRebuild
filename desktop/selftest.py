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
    from .records import Details
    from .window import Window
    from .dialogs import Confirm
    from skillrebuild import model_config, model_outputs, quiz_model

    if (
        model_config.CONFIG_PATH.parent != root
        or model_outputs.OUTPUT.parent != root
        or jobs.run_lab.ROOT != root
    ):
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
    home.execute.click()
    app.processEvents()
    assert window.records.table.rowCount() == 1, str(errors)
    batch = window.records.batches[0]
    assert batch.folder.parent == root / "实验结果" and batch.calls == 216 and batch.report.is_file()
    assert home.plot.values[0].text() == "58.97%" and home.plot.values[1].text() == "82.05%"
    home.plot.skills.button(1).click()
    assert home.plot.values[1].text() == "100.00%"
    home.plot.detail.click()
    assert window.stack.currentIndex() == 2
    dialog = Details(window.records, batch)
    assert dialog.table.rowCount() == 18
    dialog.query.setText("潮位分区")
    assert dialog.table.rowCount() == 6
    dialog.files.setCurrentIndex(1)
    assert dialog.table.rowCount() == 234
    dialog.close()
    log.append("Offline simulation OK | 216 local calls | 18 rows | graph, filters and detail view OK")
    sent = []

    def respond(req):
        sent.append(req.url.host)
        payload = json.loads(req.content)["messages"][-1]["content"]
        count = re.search(r"请依次返回 (\d+) 个", payload)
        ids = [1] * int(count[1]) if count else [2]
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
    assert "1,080" in home.preview_text.text()
    home.modes["pilot"].click()
    assert "18" in home.preview_text.text()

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
    assert 1 <= len(sent) <= 18 and window.records.table.rowCount() == 2
    model_batch = window.records.batches[0]
    assert model_batch.mode == "pilot" and model_batch.complete and len(history.curves(model_batch)) == 1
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
