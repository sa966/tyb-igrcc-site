import json

from src.core.database import encode_json_param


def test_python_objects_are_serialised():
    assert json.loads(encode_json_param({"a": 1})) == {"a": 1}
    assert json.loads(encode_json_param([1, "x"])) == [1, "x"]


def test_pre_encoded_json_text_passes_through_unchanged():
    text = json.dumps({"account_id": "abc"})
    assert encode_json_param(text) == text
    assert encode_json_param(text.encode()) == text


def test_non_json_types_fall_back_to_str():
    import uuid

    u = uuid.uuid4()
    assert json.loads(encode_json_param({"id": u})) == {"id": str(u)}


def test_plain_strings_stay_json_strings():
    # Not JSON object/array text: stored as a JSON string, as before.
    assert json.loads(encode_json_param("hello")) == "hello"
    assert json.loads(encode_json_param("123")) == "123"
    assert json.loads(encode_json_param("")) == ""
