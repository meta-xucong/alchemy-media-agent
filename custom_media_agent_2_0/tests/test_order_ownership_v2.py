"""Offline replays of indexed and pre-index receipts. No background runner."""
import json

import pytest
from app import main
from app.services import task_queue as queue
from test_compact_run_view import saved_run
from test_developer_receipts import api, delegate

KEY = "12345678-1234-4123-a123-1234567890ab"
URL = "/api/v2/order-ownership?task_id=run_existing"


@pytest.mark.parametrize("archive", ["direct", "indexed", "legacy_key", "legacy_history"])
def test_strict_original_order_read(delegate, monkeypatch, archive):
    client, _ = delegate
    run = saved_run()
    run.veyra_user_id = 25
    j = run.generation_jobs[0]
    j.outputs[0].metadata["veyra_user_id"] = 25
    payload={"veyra_user_id":25}
    tid=main._submission_task_id(KEY,25)
    sub=queue.Submission.from_request(tid,25,"creative_run",payload)
    keyed=archive!="legacy_history"
    if archive=="direct":
        queue.admit_direct(sub,run.run_id)
        main.repository.save_creative_run(run)
    else:
        queue.enqueue_creative_task(kind="creative_run", request_payload=payload, queued_run=run,
                                    submission=sub if keyed else None)
        with queue._connect() as db:
            db.execute("update v2_tasks set status='completed',result_json=queued_run_json")
            if archive.startswith("legacy"):
                db.execute("DROP TABLE v2_submissions")

    def snapshot():
        with queue._connect(read_only=True) as db:
            return list(db.iterdump())

    path=URL if keyed else URL+"&proof=history"
    headers={"X-Alchemy-Order-Key":KEY} if keyed else {}
    before=snapshot()
    good=client.get(path,headers=headers)
    assert good.status_code==200
    assert good.json()==dict(verified=True,product="v2",task_id=run.run_id,kind="creative_run",
                             proof="key" if keyed else "history")
    assert "no-store" in good.headers["cache-control"]
    assert client.get(URL+"&proof=history").status_code==(404 if keyed else 200)
    for wrong in (KEY[:-1]+"0",):
        assert client.get(URL,headers={"X-Alchemy-Order-Key":wrong}).status_code==404
    for other in (path+"&kind=image_job",path.replace("existing","other"),path+"&task_id=x"):
        assert client.get(other,headers=headers).status_code>=400
    assert snapshot()==before
    j.outputs[0].metadata["veyra_user_id"]=26
    if archive=="direct":
        main.repository.save_creative_run(run)
    else:
        with queue._connect() as db:
            db.execute("update v2_tasks set result_json=?",(run.model_dump_json(),))
    assert client.get(path,headers=headers).status_code==404
    monkeypatch.setattr(main,"verify_access_headers",lambda *a,**kw:{"user_id":26,"surfaces":["v2"]})
    assert client.get(path,headers=headers).status_code==404


def test_missing_or_conflicting_receipts_and_unowned_history(delegate):
    client,_=delegate
    assert client.get(URL+"&proof=history").status_code==404
    assert not queue.settings.task_queue_db_path.exists()
    run=saved_run()
    queue.enqueue_creative_task(kind="creative_run",request_payload={},queued_run=run)
    assert client.get(URL+"&proof=history").status_code==404
    with queue._connect() as db:
        db.execute("update v2_tasks set payload_json=?",(json.dumps({"veyra_user_id":25}),))
    queue.enqueue_creative_task(kind="creative_run",request_payload={"veyra_user_id":25},queued_run=run)
    assert client.get(URL+"&proof=history").status_code==404
