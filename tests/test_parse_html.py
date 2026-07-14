from scraper.parse import parse_html_page

HTML = """<!doctype html><html><head>
<title>SSIS-777 Some Title - JAV Guru</title>
<meta property="og:title" content="SSIS-777 Some Title">
<meta property="og:image" content="https://cdn.example/poster.jpg">
<meta property="og:description" content="Great movie description">
<meta property="article:published_time" content="2026-07-01T10:00:00+00:00">
</head><body>
<h1>SSIS-777 Some Title</h1>
<a href="https://jav.guru/actress/yui-hatano/">Yui Hatano</a>
<a href="https://jav.guru/studio/s1/">S1 Studio</a>
<a href="https://jav.guru/label/s1-no1-style/">S1 No.1 Style</a>
<a href="https://jav.guru/tag/drama/">Drama</a>
<a href="https://jav.guru/category/jav-censored/">Censored</a>
<a href="https://jav.guru/actress/yui-hatano/">Yui Hatano</a><!-- дубль -->
<a href="https://jav.guru/247167/other-movie/">Other movie</a><!-- не таксономия -->
<a href="https://other-site.com/actress/nope/">External</a><!-- чужой домен -->
</body></html>"""


def test_parse_html_page():
    d = parse_html_page("https://jav.guru/247166/ssis-777-some-title/", HTML)
    assert d["source_post_id"] == 247166
    assert d["dvd_code"] == "SSIS-777"
    assert d["title"] == "SSIS-777 Some Title"
    assert d["release_date"] == "2026-07-01"
    assert d["poster_url"] == "https://cdn.example/poster.jpg"
    assert d["description"] == "Great movie description"
    kinds = {(e["kind"], e["name"]) for e in d["entities"]}
    assert kinds == {
        ("actress", "Yui Hatano"),
        ("studio", "S1 Studio"),
        ("label", "S1 No.1 Style"),
        ("tag", "Drama"),
        ("category", "Censored"),
    }


def test_parse_html_title_suffix_stripped():
    html = '<title>ABC-123 Movie | JAV GURU – watch online</title>'
    d = parse_html_page("https://jav.guru/1/x/", f"<html><head>{html}</head></html>")
    assert d["title"] == "ABC-123 Movie"
