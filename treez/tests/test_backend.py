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
    assert c.save("stem", "half", "dark") and c.score() == 10
    assert c.save("stem", "ok", "clear") and c.score() == 20
    assert not c.save("stem", "half", "dark again") and not c.save("roof", "ok", "?")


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
