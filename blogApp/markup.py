import html
import posixpath
import re
from urllib.parse import unquote, urlsplit

import markdown
import nh3
from django.conf import settings
from django.utils.html import strip_tags
from django.utils.safestring import mark_safe


_ALLOWED_TAGS = {
    "a", "blockquote", "br", "code", "del", "em", "h1", "h2", "h3", "h4",
    "h5", "h6", "hr", "img", "li", "ol", "p", "pre", "strong", "table",
    "tbody", "td", "th", "thead", "tr", "ul",
}
_ALLOWED_ATTRIBUTES = {
    "a": {"href", "title"},
    "code": {"class"},
    "h1": {"id"},
    "h2": {"id"},
    "h3": {"id"},
    "h4": {"id"},
    "h5": {"id"},
    "h6": {"id"},
    "img": {"src", "alt", "title"},
    "ol": {"start"},
}
_BLOCK_END_TAGS = re.compile(
    r"</(?:blockquote|h[1-6]|li|ol|p|pre|table|tbody|td|th|thead|tr|ul)>",
    re.IGNORECASE,
)
_LANGUAGE_CLASS = re.compile(r"language-[A-Za-z0-9_+-]{1,48}\Z")
_CODE_BLOCK = re.compile(r"<pre>(.*?)</pre>", re.DOTALL)


def _add_code_copy_controls(markup):
    def replace(match):
        return (
            '<div class="code-block not-prose" x-data="{copied:false}">'
            '<div class="code-toolbar">'
            '<span>Code</span>'
            '<button type="button" '
            '@click="if(!navigator.clipboard){window.toast.error(\'Clipboard access unavailable\');return}'
            'navigator.clipboard.writeText($el.closest(\'.code-block\').querySelector(\'pre code\').innerText)'
            '.then(()=>{copied=true;setTimeout(()=>copied=false,1500)})'
            '.catch(()=>window.toast.error(\'Unable to copy code\'))">'
            '<i data-lucide="copy" class="h-3 w-3"></i>'
            '<span x-text="copied?\'Copied\':\'Copy code\'">Copy code</span>'
            "</button></div>"
            '<div class="code-body">'
            f"{match.group(0)}"
            "</div></div>"
        )

    return _CODE_BLOCK.sub(replace, markup)


def _is_safe_link(value):
    value = value.strip()
    if not value or "\\" in value or value.startswith("//"):
        return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    if parsed.scheme:
        return parsed.scheme.lower() in {"http", "https", "mailto"}
    return not parsed.netloc


def _is_safe_image(value):
    value = value.strip()
    if not value or "\\" in value:
        return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    if parsed.scheme:
        return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc)
    if parsed.netloc or value.startswith("//"):
        return False

    media_url = unquote(settings.MEDIA_URL)
    media_path = posixpath.normpath("/" + media_url.lstrip("/"))
    decoded_path = unquote(parsed.path)
    image_path = posixpath.normpath("/" + decoded_path.lstrip("/"))
    if any(part == ".." for part in decoded_path.split("/")):
        return False
    return image_path == media_path or image_path.startswith(media_path.rstrip("/") + "/")


def _attribute_filter(tag, attribute, value):
    if tag == "a" and attribute == "href":
        return value if _is_safe_link(value) else None
    if tag == "img" and attribute == "src":
        return value if _is_safe_image(value) else None
    if tag == "code" and attribute == "class":
        return next(
            (class_name for class_name in value.split() if _LANGUAGE_CLASS.fullmatch(class_name)),
            None,
        )
    return value


def _flatten_toc(tokens, level=1):
    headings = []
    for token in tokens:
        headings.append({
            "id": token["id"],
            "name": token["name"],
            "level": level,
        })
        headings.extend(_flatten_toc(token.get("children", []), level + 1))
    return headings


def _render_source(source, with_toc=False, code_tools=False):
    parser = markdown.Markdown(extensions=["extra", "toc"] if with_toc else ["extra"])
    rendered = parser.convert(html.escape(source or ""))
    sanitized = nh3.clean(
        rendered,
        tags=_ALLOWED_TAGS,
        clean_content_tags={"script", "style"},
        attributes=_ALLOWED_ATTRIBUTES,
        attribute_filter=_attribute_filter,
        link_rel="nofollow noopener noreferrer",
        url_schemes={"http", "https", "mailto"},
    )
    toc = _flatten_toc(parser.toc_tokens) if with_toc else []
    if code_tools:
        sanitized = _add_code_copy_controls(sanitized)
    return mark_safe(sanitized), toc


def render_markdown(source):
    rendered, _ = _render_source(source)
    return rendered


def render_markdown_document(source, *, code_tools=False):
    return _render_source(source, with_toc=True, code_tools=code_tools)


def excerpt_from(source, n=200):
    if not source or n <= 0:
        return ""
    rendered = markdown.Markdown(extensions=["extra"]).convert(html.escape(source))
    text = html.unescape(strip_tags(_BLOCK_END_TAGS.sub(" ", rendered)))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= n:
        return text
    if n <= 3:
        return text[:n]
    return text[:n - 3].rstrip() + "..."
