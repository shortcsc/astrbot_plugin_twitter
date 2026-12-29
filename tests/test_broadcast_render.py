from bs4 import BeautifulSoup


def test_nitter_broadcast_card_and_text_spacing(api_module):
    api = api_module.TwitterAPI(nitter_url="https://nitter.test")
    soup = BeautifulSoup(
        '<div class="main-tweet">'
        '<div class="tweet-content media-body">Watch <a>@a</a> and '
        '<a>@b</a><br>live <a href="/i/broadcasts/123">broadcast</a></div>'
        '<div class="card"><a class="card-container" href="/i/broadcasts/123">'
        '<video poster="/pic/poster.jpg"></video></a></div></div>',
        "html.parser",
    )
    content = soup.select_one(".tweet-content")
    card = api._extract_nitter_card(soup.select_one(".main-tweet"))
    assert api._extract_tweet_text(content) == "Watch @a and @b\nlive"
    assert card["url"] == "https://x.com/i/broadcasts/123"
    assert card["is_video"] is True
    assert card["domain"] == ""
    assert card["image"] == "https://nitter.test/pic/poster.jpg"
