import time
import zlib

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from core_helpers import OTHER_ID, USER_ID, call, gateway_presence, seed_user
from statuscord.api import socket as socket_mod
from statuscord.runtime import Runtime


def _hello(ws) -> None:  # type: ignore[no-untyped-def]
    hello = ws.receive_json()
    assert hello == {"op": 1, "d": {"heartbeat_interval": 30000}}


def test_single_subscription_init_and_update(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID)
    with client.websocket_connect("/socket") as ws:
        _hello(ws)
        ws.send_json({"op": 2, "d": {"subscribe_to_id": USER_ID}})
        init = ws.receive_json()
        assert init["op"] == 0 and init["t"] == "INIT_STATE" and "seq" not in init  # Lanyard sends no seq
        assert init["d"]["discord_status"] == "offline" and init["d"]["discord_user"]["id"] == USER_ID
        ws.send_json({"op": 3})
        call(client, runtime.collector.handle_presence, gateway_presence())
        update = ws.receive_json()
        assert update["t"] == "PRESENCE_UPDATE" and "seq" not in update
        assert update["d"]["discord_status"] == "online" and "user_id" not in update["d"]
        assert update["d"]["spotify"]["song"] == "Let Go"


def test_multi_subscription_includes_user_id(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID)
    with client.websocket_connect("/socket") as ws:
        _hello(ws)
        ws.send_json({"op": 2, "d": {"subscribe_to_ids": [USER_ID, OTHER_ID]}})
        init = ws.receive_json()
        assert init["t"] == "INIT_STATE" and list(init["d"]) == [USER_ID]  # OTHER_ID is not public
        call(client, runtime.collector.handle_presence, gateway_presence())
        update = ws.receive_json()
        assert update["t"] == "PRESENCE_UPDATE" and update["d"]["user_id"] == USER_ID


def test_native_format(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID, presence=gateway_presence())
    with client.websocket_connect("/socket?format=statuscord") as ws:
        _hello(ws)
        ws.send_json({"op": 2, "d": {"subscribe_to_id": USER_ID}})
        init = ws.receive_json()
        assert init["d"]["presence"]["platforms"] == {"desktop": "online", "mobile": "idle"}
        assert init["d"]["profile"]["display_name"] == "Phineas"
        assert init["seq"] == 1  # native format numbers its events


def test_withdrawn_consent_sends_offline_then_nothing(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID, presence=gateway_presence())
    with client.websocket_connect("/socket") as ws:
        _hello(ws)
        ws.send_json({"op": 2, "d": {"subscribe_to_id": USER_ID}})
        assert ws.receive_json()["d"]["discord_status"] == "online"
        call(client, runtime.set_publication, USER_ID, False)
        update = ws.receive_json()
        assert update["d"]["discord_status"] == "offline" and update["d"]["activities"] == []
        assert update["d"]["discord_user"]["username"] == ""  # no profile data after withdrawal
        assert USER_ID not in runtime.hub.by_user
        call(client, runtime.set_publication, USER_ID, True)
        ws.send_json({"op": 2, "d": {"subscribe_to_ids": []}})
        assert ws.receive_json()["t"] == "INIT_STATE"  # not resubscribed when the same ID goes public


def test_unsubscribe(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID)
    with client.websocket_connect("/socket") as ws:
        _hello(ws)
        ws.send_json({"op": 2, "d": {"subscribe_to_ids": [USER_ID]}})
        ws.receive_json()
        ws.send_json({"op": 4, "d": {"unsubscribe_from_id": USER_ID}})
        ws.send_json({"op": 3})
        call(client, runtime.collector.handle_presence, gateway_presence())
        assert runtime.hub.by_user.get(USER_ID, set()) == set()


def test_unsubscribe_all_and_unknown_shape(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID)
    with client.websocket_connect("/socket") as ws:
        _hello(ws)
        ws.send_json({"op": 2, "d": {"subscribe_to_ids": [USER_ID, OTHER_ID]}})
        ws.receive_json()
        ws.send_json({"op": 4, "d": {"something_else": True}})  # ignored, connection stays open
        ws.send_json({"op": 4})
        ws.send_json({"op": 4, "d": {"unsubscribe_from_all": True}})
        ws.send_json({"op": 2, "d": {"subscribe_to_id": USER_ID}})  # still usable afterwards
        assert ws.receive_json()["t"] == "INIT_STATE"
        assert set(runtime.hub.by_user) == {USER_ID}


def test_repeated_initialize_gets_own_init_state(client: TestClient, runtime: Runtime) -> None:
    call(client, seed_user, runtime, USER_ID)
    call(client, seed_user, runtime, OTHER_ID, slug="other")
    with client.websocket_connect("/socket") as ws:
        _hello(ws)
        ws.send_json({"op": 2, "d": {"subscribe_to_id": USER_ID}})
        assert ws.receive_json()["d"]["discord_user"]["id"] == USER_ID
        ws.send_json({"op": 2, "d": {"subscribe_to_ids": [OTHER_ID]}})
        assert list(ws.receive_json()["d"]) == [OTHER_ID]  # only the IDs named in this Initialize
        call(client, runtime.collector.handle_presence, gateway_presence())
        update = ws.receive_json()
        assert update["d"]["discord_user"]["id"] == USER_ID and update["d"]["user_id"] == USER_ID


def test_unknown_single_id_gets_empty_init_state(client: TestClient) -> None:
    with client.websocket_connect("/socket") as ws:
        _hello(ws)
        ws.send_json({"op": 2, "d": {"subscribe_to_id": "abc"}})
        assert ws.receive_json() == {"op": 0, "t": "INIT_STATE", "d": {}}
        ws.send_json({"op": 2, "d": {"subscribe_to_ids": []}})
        assert ws.receive_json() == {"op": 0, "t": "INIT_STATE", "d": {}}


def test_zlib_compression(client: TestClient, runtime: Runtime) -> None:
    import json

    with client.websocket_connect("/socket?compression=zlib_json") as ws:
        hello = json.loads(zlib.decompress(ws.receive_bytes()))
        assert hello["op"] == 1


def test_idle_timeout_reset_by_any_frame(client: TestClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(socket_mod, "IDLE_TIMEOUT_S", 0.4)
    with client.websocket_connect("/socket") as ws:
        _hello(ws)
        for _ in range(4):  # any client frame (not only op 3) keeps the socket alive
            time.sleep(0.15)
            ws.send_json({"op": 4, "d": {}})
        time.sleep(0.15)
        ws.send_json({"op": 2, "d": {"subscribe_to_ids": []}})
        assert ws.receive_json()["t"] == "INIT_STATE"
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4008 and exc.value.reason == "idle_timeout"


@pytest.mark.parametrize(
    ("message", "code", "reason"),
    [
        ({"op": 9}, 4004, "unknown_opcode"),
        ({"d": {}}, 4004, "unknown_opcode"),
        ({"op": "3"}, 4004, "unknown_opcode"),
        ({"op": 2}, 4005, "requires_data_object"),
        ({"op": 2, "d": None}, 4005, "requires_data_object"),
        ({"op": 2, "d": {}}, 4005, "requires_data_object"),
        ({"op": 2, "d": []}, 4005, "requires_data_object"),
        ("not json", 4006, "invalid_payload"),
        ([1, 2], 4006, "invalid_payload"),
        ({"op": 2, "d": {"foo": 1}}, 4006, "invalid_payload"),
        ({"op": 2, "d": {"subscribe_to_ids": "123456789012345678"}}, 4006, "invalid_payload"),
        ({"op": 2, "d": {"subscribe_to_all": "yes"}}, 4006, "invalid_payload"),
        ({"op": 2, "d": {"subscribe_to_all": True}}, 4010, "subscribe_to_all_unsupported"),
    ],
)
def test_protocol_errors_close_connection(client: TestClient, message, code: int, reason: str) -> None:  # type: ignore[no-untyped-def]
    with client.websocket_connect("/socket") as ws:
        _hello(ws)
        if isinstance(message, str):
            ws.send_text(message)
        else:
            ws.send_json(message)
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == code
        assert exc.value.reason == reason
