"""FIR fields and native numerals must preserve original Unicode source spans."""

import pytest

from app.extractors.pipeline import run_extraction


@pytest.mark.parametrize(
    ("text", "name", "phone", "location"),
    [
        ("शिकायतकर्ता का नाम: रवि कुमार\nफ़ोन: ९१२३४५६७८९\nघटनास्थल: नई दिल्ली", "रवि कुमार", "९१२३४५६७८९", "नई दिल्ली"),
        ("ఫిర్యాదుదారు పేరు: రవి కుమార్\nఫోన్: ౯౧౨౩౪౫౬౭౮౯\nఘటనా స్థలం: హైదరాబాద్", "రవి కుమార్", "౯౧౨౩౪౫౬౭౮౯", "హైదరాబాద్"),
    ],
)
def test_native_fir_fields_and_digit_offsets(text, name, phone, location):
    entities = run_extraction(text, source_field="document_text")
    by_kind = {entity.entity_type: entity for entity in entities}
    assert by_kind["PERSON"].value == name
    assert by_kind["LOCATION"].value == location
    assert by_kind["PHONE"].value == phone
    assert by_kind["PHONE"].normalized_value == "+919123456789"
    assert all(text[item.start_offset:item.end_offset] == item.value for item in entities)
