from django.test import SimpleTestCase

from blogApp.markup import (
    _attribute_filter,
    excerpt_from,
    render_markdown,
    render_markdown_document,
)
from blogApp.templatetags.blog_extras import render_post_body


class MarkdownRenderingTests(SimpleTestCase):
    def test_markdown_is_rendered_and_heading_ids_are_returned(self):
        rendered, toc = render_markdown_document(
            "## A safe heading\n\n**Bold text** and `inline code`."
        )

        self.assertIn('<h2 id="a-safe-heading">A safe heading</h2>', rendered)
        self.assertIn("<strong>Bold text</strong>", rendered)
        self.assertEqual(toc, [{"id": "a-safe-heading", "name": "A safe heading", "level": 1}])

    def test_raw_html_and_dangerous_links_are_not_executable(self):
        rendered = render_markdown(
            '<script>alert("xss")</script>\n\n[bad](javascript:alert(1))'
        )

        self.assertNotIn("<script", rendered.lower())
        self.assertNotIn("javascript:", rendered.lower())
        self.assertIn("&lt;script&gt;", rendered)

    def test_image_sources_are_limited_to_http_or_media_urls(self):
        rendered = render_markdown(
            "![local](media/image.png) "
            "![rooted](/media/rooted.png) "
            "![remote](https://images.example.test/photo.png) "
            "![bad](data:image/svg+xml;base64,PHN2Zy8+) "
            "![protocol-relative](//images.example.test/photo.png)"
        )

        self.assertIn('src="media/image.png"', rendered)
        self.assertIn('src="/media/rooted.png"', rendered)
        self.assertIn('src="https://images.example.test/photo.png"', rendered)
        self.assertNotIn("data:image", rendered)
        self.assertNotIn('src="//images.example.test', rendered)

    def test_code_classes_are_limited_to_language_names(self):
        rendered = render_markdown(
            "```python\nprint('safe')\n```"
        )

        self.assertIn('class="language-python"', rendered)
        self.assertEqual(
            _attribute_filter("code", "class", "language-python unwanted"),
            "language-python",
        )
        self.assertIsNone(_attribute_filter("code", "class", "unwanted"))

    def test_code_copy_controls_are_added_after_markdown_sanitization(self):
        rendered, _ = render_markdown_document(
            "```python\nprint('safe')\n```",
            code_tools=True,
        )

        self.assertIn('class="code-block not-prose"', rendered)
        self.assertIn("Copy code", rendered)
        self.assertIn('class="language-python"', rendered)
        self.assertNotIn("<script", rendered.lower())

    def test_excerpt_uses_rendered_text_and_preserves_existing_length(self):
        excerpt = excerpt_from("**short**\n\nsecond paragraph")

        self.assertEqual(excerpt, "short second paragraph")
        self.assertEqual(len(excerpt_from("a" * 300)), 200)
        self.assertTrue(excerpt_from("a" * 300).endswith("..."))

    def test_post_body_template_filter_uses_shared_renderer(self):
        self.assertEqual(render_post_body("**shared**"), render_markdown("**shared**"))
