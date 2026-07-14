from scraper.parse import classify_taxonomy, movie_from_wp_post, term_ids_by_taxonomy

POST = {
    "id": 247166,
    "date": "2026-07-10T12:00:00",
    "modified": "2026-07-11T08:30:00",
    "link": "https://jav.guru/247166/some-title/",
    "title": {"rendered": "ABC-123 Some Movie &#8211; Title"},
    "content": {"rendered": '<p><img src="https://cdn.example/poster.jpg"></p><p>text</p>'},
    "excerpt": {"rendered": "<p>Short description</p>"},
    "categories": [12],
    "tags": [101, 502],
    "actress": [7],
}


def test_movie_from_wp_post():
    m = movie_from_wp_post(POST)
    assert m["source_post_id"] == 247166
    assert m["dvd_code"] == "ABC-123"
    assert m["title"] == "ABC-123 Some Movie – Title"
    assert m["release_date"] == "2026-07-10"
    assert m["poster_url"] == "https://cdn.example/poster.jpg"
    assert m["description"] == "Short description"
    assert m["source_url"] == "https://jav.guru/247166/some-title/"


def test_term_ids_by_taxonomy():
    ids = term_ids_by_taxonomy(POST, {"categories", "tags", "actress", "studio"})
    assert ids == {"categories": [12], "tags": [101, 502], "actress": [7]}


def test_classify_taxonomy():
    assert classify_taxonomy("actress") == "actress"
    assert classify_taxonomy("makers") == "studio"
    assert classify_taxonomy("labels") == "label"
    assert classify_taxonomy("categories") == "category"
    assert classify_taxonomy("something-weird") == "tag"
