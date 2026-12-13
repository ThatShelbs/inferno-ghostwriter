"""Reading a published story's HTML (Medium's editor, its RSS feed, its page) back into the app's Markdown."""

from __future__ import annotations

from inferno_ghostwriter.published.html_md import html_to_post
from inferno_ghostwriter.published.reader import feed_urls, find_in_feed, is_draft, story_id

EDITOR = """
<h3 class="graf graf--h3 graf--leading graf--title">Pie Charts Are Lame</h3>
<h4 class="graf graf--h4 graf-after--h3 graf--subtitle">A short roast.</h4>
<figure class="graf graf--figure"><div class="aspectRatioPlaceholder"><img class="graf-image"
  src="https://miro.medium.com/v2/resize:fit:1400/1*abc.png" alt="A pie"></div>
  <figcaption class="imageCaption">The opener; Author: Test Writer</figcaption></figure>
<p class="graf graf--p">Pie charts are <strong class="markup--strong">everywhere</strong>, see
  <a href="https://example.com/x" class="markup--anchor">this</a>.</p>
<h3 class="graf graf--h3">Why they fail</h3>
<p class="graf graf--p">Angles are <em class="markup--em">hard</em>.</p>
<pre class="graf graf--pre" data-code-block-lang="python">import pandas as pd<br>df = pd.read_csv("x.csv")</pre>
<h4 class="graf graf--h4">A footnote</h4>
<ul><li>One</li><li>Two <code>x</code></li></ul>
<blockquote class="graf graf--blockquote">Quote here</blockquote>
<p><strong>[Image 3 of 3: paste it here]</strong></p>
<script>alert(1)</script>
"""


def test_medium_editor_copy() -> None:
    post = html_to_post(EDITOR)
    assert post.title == "Pie Charts Are Lame" and post.subtitle == "A short roast."
    assert len(post.images) == 1
    assert post.images[0].src.endswith("1*abc.png") and post.images[0].alt == "A pie"
    assert post.images[0].caption == "The opener; Author: Test Writer"
    assert post.body == (
        "{{published:0}}\n\n"
        "Pie charts are **everywhere**, see [this](https://example.com/x).\n\n"
        "## Why they fail\n\n"
        "Angles are *hard*.\n\n"
        '```python\nimport pandas as pd\ndf = pd.read_csv("x.csv")\n```\n\n'
        "### A footnote\n\n"
        "- One\n- Two `x`\n\n"
        "> Quote here\n\n"
        "{{marker:3}}\n"
    )
    assert post.words > 10


RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:content="http://purl.org/rss/1.0/modules/content/" version="2.0"><channel>
<item><title>Another story</title><link>https://medium.com/@writer/another-story-111111111111</link>
  <guid isPermaLink="false">https://medium.com/p/111111111111</guid>
  <content:encoded><![CDATA[<p>Wrong one.</p>]]></content:encoded></item>
<item><title>Pie Charts Are Lame</title><link>https://medium.com/@writer/pie-charts-are-lame-3f2a9c1b0e7d?source=rss</link>
  <guid isPermaLink="false">https://medium.com/p/3f2a9c1b0e7d</guid>
  <content:encoded><![CDATA[<h3>Pie Charts Are Lame</h3><h4>A short roast.</h4>
  <figure><img alt="" src="https://cdn-images-1.medium.com/max/1024/1*x.png" /><figcaption>Slices</figcaption></figure>
  <p>Body text.</p><h3>Section</h3><p>More.</p>]]></content:encoded></item>
</channel></rss>"""


def test_rss_item_is_found_and_read() -> None:
    url = "https://medium.com/@writer/pie-charts-are-lame-3f2a9c1b0e7d"
    assert story_id(url) == "3f2a9c1b0e7d" and story_id("https://medium.com/p/3f2a9c1b0e7d/edit") == "3f2a9c1b0e7d"
    assert feed_urls(url) == ["https://medium.com/feed/@writer"]
    assert feed_urls("https://medium.com/towards-x/a-post-3f2a9c1b0e7d") == ["https://medium.com/feed/towards-x"]
    assert feed_urls("https://writer.medium.com/a-post-3f2a9c1b0e7d")[0] == "https://medium.com/feed/@writer"
    assert feed_urls("https://blog.example.com/a-post-3f2a9c1b0e7d") == ["https://blog.example.com/feed"]
    assert is_draft("https://medium.com/p/3f2a9c1b0e7d/edit") and not is_draft(url)
    found = find_in_feed(RSS, url)
    assert found is not None and found.source == "feed" and found.title == "Pie Charts Are Lame"
    post = html_to_post(found.html, title_hint=found.title)
    assert post.title == "Pie Charts Are Lame" and post.subtitle == "A short roast."
    assert post.body == "{{published:0}}\n\nBody text.\n\n## Section\n\nMore.\n"
    assert post.images[0].caption == "Slices"
    assert find_in_feed(RSS, "https://medium.com/@writer/missing-222222222222") is None


PAGE = """<html><head><title>x</title></head><body><nav>Sign in</nav><article><div>
<h1 class="pw-post-title" data-testid="storyTitle">Pie Charts Are Lame</h1>
<h2 class="pw-subtitle-paragraph">A short roast.</h2>
<p class="pw-author">Test Writer</p><button>Follow</button><span>5 min read</span>
<figure><div role="button">Press enter or click to view image in full size</div><picture>
<source srcset="https://miro.medium.com/v2/resize:fit:640/a.png 640w, https://miro.medium.com/v2/resize:fit:1400/a.png 1400w">
<img alt="" src="https://miro.medium.com/v2/resize:fit:640/a.png"></picture><figcaption>Cap</figcaption></figure>
<p class="pw-post-body-paragraph">Body &amp; more.</p>
<h2 class="pw-post-body-paragraph">Section</h2>
<p class="pw-post-body-paragraph">End.</p>
</div></article><footer>Help</footer></body></html>"""


def test_medium_page_skips_chrome() -> None:
    post = html_to_post(PAGE)
    assert post.title == "Pie Charts Are Lame" and post.subtitle == "A short roast."
    assert post.images[0].src == "https://miro.medium.com/v2/resize:fit:1400/a.png" and post.images[0].caption == "Cap"
    assert post.body == "{{published:0}}\n\nBody & more.\n\n## Section\n\nEnd.\n"


def test_generic_article_with_italic_subtitle() -> None:
    post = html_to_post("<h1>Title</h1><p><em>The subtitle.</em></p><p>Text with <b><strong>bold</strong></b>.</p>")
    assert post.title == "Title" and post.subtitle == "The subtitle."
    assert post.body == "Text with **bold**.\n"
