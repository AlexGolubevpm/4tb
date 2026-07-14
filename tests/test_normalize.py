from scraper.normalize import clean_text, extract_dvd_code


def test_extract_plain_code():
    assert extract_dvd_code("ABP-123 Some Title") == "ABP-123"


def test_extract_lowercase_no_hyphen():
    assert extract_dvd_code("Watch abp00123 online") == "ABP-123"


def test_extract_leading_zeros_stripped():
    assert extract_dvd_code("SSIS-00777") == "SSIS-777"


def test_extract_code_mid_title():
    assert extract_dvd_code("[EngSub] MIDE-882 Title here") == "MIDE-882"


def test_no_code():
    assert extract_dvd_code("Just a title without code") is None
    assert extract_dvd_code(None) is None
    assert extract_dvd_code("") is None


def test_clean_text():
    assert clean_text("A &amp; B\n\n  C") == "A & B C"
    assert clean_text("   ") is None
