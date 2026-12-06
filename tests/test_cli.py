

def test_source_urls_can_be_listed_in_one_value():
    from factflow.cli import split_urls
    assert split_urls(["https://a.edu/x https://b.edu/y,https://c.gov/z", "http://insecure.example/q"]) == ["https://a.edu/x", "https://b.edu/y", "https://c.gov/z"]
