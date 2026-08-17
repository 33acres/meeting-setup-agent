from app.settings import normalize_event_type_id


def test_normalize_event_type_id_accepts_plain_id():
    assert normalize_event_type_id("42u7qtlY") == "42u7qtlY"


def test_normalize_event_type_id_extracts_id_from_booking_page_url():
    assert normalize_event_type_id("https://www.jicoo.com/t/TMzPUnScqW70/e/42u7qtlY") == "42u7qtlY"
