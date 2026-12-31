import asyncio

import call
import pytest
import server
from checklist import SUBJECTS, Checklist
from fake_openai import FakeModel, fake_client
from fastapi.testclient import TestClient
from prompts import UNSAFE

SITE = {"host": "testserver", "origin": "https://testserver"}


@pytest.fixture
def phone(monkeypatch):
    monkeypatch.setattr(server, "state", server.State())
    return TestClient(server.app, base_url="https://testserver")


def code_for(subject):
    return next(code for code, s in server.state.codes.items() if s == subject)


def test_points_add_up_to_100():
    assert all(sum(i["points"] for i in s["items"]) == 100 for s in SUBJECTS.values())


def test_uncertain_is_half_and_can_be_improved():
    c = Checklist("plant")
    assert c.save("stem", "Seen", False, "dark") and c.score() == 10
    assert c.save("stem", "Seen", True, "clear") and c.score() == 20
    assert not c.save("stem", "Seen", False, "dark again") and not c.save("roof", "Seen", True, "?")


def test_an_item_asked_in_vain_waits_behind_the_others():
    c = Checklist("plant")
    c.tries["size"] = 1
    assert c.next()["id"] == "wires"
    c.tries = dict.fromkeys(c.items, 2)
    assert c.next() is None


@pytest.mark.parametrize("line", ["צעד אחד אחורה בבקשה", "לכו קצת אחורה", "טפסו על הכיסא", "Please step back", "Move back a bit", "Now climb up"])
def test_unsafe_lines_are_caught(line):
    assert UNSAFE.search(line)


@pytest.mark.parametrize("line", ["אל תיגעו בכבלים", "לא תיגעו בכלום", "הראו לי את העלים", "Don't touch the cables", "Turn the phone a little"])
def test_safe_lines_pass(line):
    assert not UNSAFE.search(line)


def test_login(phone):
    assert phone.get("/me").status_code == 401
    assert phone.post("/login", json={"code": "WRONG1"}).status_code == 401
    reply = phone.post("/login", json={"code": code_for("plant").lower()})
    assert reply.json()["subject"] == "plant" and "HttpOnly" in reply.headers["set-cookie"]
    assert phone.get("/me").status_code == 200


def test_too_many_wrong_codes_lock_the_login(phone):
    for _ in range(server.MAX_WRONG_CODES):
        phone.post("/login", json={"code": "WRONG1"})
    assert phone.post("/login", json={"code": code_for("plant")}).status_code == 429


@pytest.mark.parametrize("change", ["no login", "other site", "all used", "busy"])
def test_who_may_not_call(phone, change):
    if change != "no login":
        phone.post("/login", json={"code": code_for("plant")})
    server.state.calls = server.MAX_CALLS if change == "all used" else 0
    server.state.busy = change == "busy"
    with phone.websocket_connect("wss://testserver/call", headers=SITE | ({"origin": "https://evil.test"} if change == "other site" else {})) as line:
        assert "problem" in line.receive_json()


def test_a_call_fills_the_checklist(phone, monkeypatch):
    model, settings = FakeModel(), {}
    monkeypatch.setattr(call, "AsyncOpenAI", fake_client(model, settings))
    phone.post("/login", json={"code": code_for("plant")})
    with phone.websocket_connect("wss://testserver/call", headers=SITE) as line:
        line.send_json({"language": "he", "offer": "offer sdp"})
        assert line.receive_json() == {"answer": "answer to offer"}
        assert line.receive_json() == {"next": "size"}
        assert "הצמח" in line.receive_json()["caption"]
        model.call_tool("size")
        assert line.receive_json() == {"found": {"id": "size", "state": "ok", "note": "note"}, "score": 15.0}
        assert line.receive_json() == {"next": "wires"}
        model.happen("session.output_transcript.delta", delta=" צעד אחורה")
        line.receive_json()
        line.send_text("done")
        while "ended" not in (message := line.receive_json()):
            assert "caption" in message
    kinds = [event["type"] for event in model.sent]
    assert kinds.index("response.item.create") < kinds.index("response.create")
    assert any("נשארים במקום" in event.get("content", "") for event in model.sent)
    assert settings["client"]["data_channel"]["allowed_client_events"] == [] and not server.state.busy


def filmed_tree(**answers):
    c = Checklist("tree")
    for item, answer in answers.items():
        c.save(item, answer, True, "seen")
    server.state.scans.add(c)
    return next(reversed(server.state.scans.all))


def test_only_answers_from_the_table_count():
    c = Checklist("tree")
    assert not c.save("size", "Very tall", True, "") and c.save("size", "30 to 60 ft", True, "")
    assert c.save("trunk", "Rot, hollow or dead", False, "maybe a hole") and c.answers()["trunk"] == "Not sure"


def test_the_film_never_clears_the_wires():
    c = Checklist("tree")
    c.save("wires", "None", True, "no wires in the picture")
    assert c.answers()["wires"] == "Not sure" and c.found["wires"]["state"] == "half"


def test_only_the_owner_sees_scans(phone):
    phone.post("/login", json={"code": code_for("tree")})
    assert phone.get("/scans").status_code == 401


def test_the_owner_checks_and_approves(phone):
    number = filmed_tree(job="Removal", size="60 to 80 ft", under="House, pool or fence", access="People only", drag="Long and sloped",
                         trunk="Rot, hollow or dead", stump="Yes", haul="Yes", wires="Near or touching")  # fmt: skip
    phone.post("/login", json={"code": code_for("owner")})
    scan = phone.get("/scans").json()[0]
    assert scan["open"] == ["wires"] and [o["with_crane"] for o in scan["options"]] == [False, True]
    assert phone.post(f"/scans/{number}/approve", json={"price": 5000}).status_code == 409
    scan = phone.post(f"/scans/{number}", json={"answers": {"crane": "No"}, "utility_called": True}).json()
    assert scan["open"] == [] and [o["price"] for o in scan["options"]] == [18 * 240 + 260 + 200]
    assert phone.post(f"/scans/{number}/approve", json={"price": 5000}).json()["approved"] == 5000


def test_a_trim_can_be_approved_from_the_film_once_wires_are_cleared(phone):
    number = filmed_tree(job="Trim", size="Up to 30 ft")
    assert state_open(number) == ["wires"]
    server.state.scans.change(number, {"wires": "None"}, False)
    assert state_open(number) == []


def state_open(number):
    return server.state.scans.view(number)["open"]


def test_the_call_ends_when_its_time_is_over(monkeypatch):
    monkeypatch.setattr(call, "MAX_SECONDS", 0)
    model = FakeModel()
    monkeypatch.setattr(call, "AsyncOpenAI", fake_client(model))

    async def phone(_):
        pass

    asyncio.run(asyncio.wait_for(call.Call("tree", "en", phone).run("offer"), 5))
    assert model.sent[-1]["type"] == "session.close"


def test_the_call_moves_on_from_an_item_that_does_not_work(monkeypatch):
    monkeypatch.setattr(call, "ITEM_SECONDS", 0)
    model, shown = FakeModel(), []
    monkeypatch.setattr(call, "AsyncOpenAI", fake_client(model))

    async def phone(message):
        shown.append(message.get("next"))

    talk = call.Call("plant", "en", phone)

    async def film():
        running = asyncio.create_task(talk.run("offer"))
        await asyncio.sleep(1.2)
        await talk.close()
        await running

    asyncio.run(film())
    assert [item for item in shown if item][:3] == ["size", "wires", "around"]
