from django import template
from blogApp.validators import MAX_IMAGE_MB
from django.utils import timezone
from datetime import timedelta
from urllib.parse import urlencode, parse_qs, urlunparse, urlparse
import re

register = template.Library()


@register.simple_tag
def max_image_mb():
    return MAX_IMAGE_MB


@register.filter
def short_timesince(value):
    """
    Human-readable time difference: "just now", "5m ago", "2h ago", "3d ago", "Nov 12"
    """
    if not value:
        return ""

    now = timezone.now()
    diff = now - value

    if diff < timedelta(minutes=1):
        return "just now"
    elif diff < timedelta(hours=1):
        minutes = int(diff.total_seconds() / 60)
        return f"{minutes}m ago"
    elif diff < timedelta(days=1):
        hours = int(diff.total_seconds() / 3600)
        return f"{hours}h ago"
    elif diff < timedelta(days=30):
        days = diff.days
        return f"{days}d ago"
    else:
        return value.strftime("%b %d")


@register.filter
def category_classes(color_name, variant=None):
    """
    Return all Tailwind classes for a color, or one named class variant.
    All classes are written out in full for Tailwind CDN to see them.
    """
    color_map = {
        'blue': {
            'pill': 'bg-blue-400/10 text-blue-300 border-blue-400/20',
            'dot': 'bg-blue-400',
            'ring': 'ring-blue-400/50',
            'glow': 'bg-blue-500/10',
        },
        'violet': {
            'pill': 'bg-violet-400/10 text-violet-300 border-violet-400/20',
            'dot': 'bg-violet-400',
            'ring': 'ring-violet-400/50',
            'glow': 'bg-violet-500/10',
        },
        'emerald': {
            'pill': 'bg-emerald-400/10 text-emerald-300 border-emerald-400/20',
            'dot': 'bg-emerald-400',
            'ring': 'ring-emerald-400/50',
            'glow': 'bg-emerald-500/10',
        },
        'amber': {
            'pill': 'bg-amber-400/10 text-amber-300 border-amber-400/20',
            'dot': 'bg-amber-400',
            'ring': 'ring-amber-400/50',
            'glow': 'bg-amber-500/10',
        },
        'rose': {
            'pill': 'bg-rose-400/10 text-rose-300 border-rose-400/20',
            'dot': 'bg-rose-400',
            'ring': 'ring-rose-400/50',
            'glow': 'bg-rose-500/10',
        },
        'cyan': {
            'pill': 'bg-cyan-400/10 text-cyan-300 border-cyan-400/20',
            'dot': 'bg-cyan-400',
            'ring': 'ring-cyan-400/50',
            'glow': 'bg-cyan-500/10',
        },
        'pink': {
            'pill': 'bg-pink-400/10 text-pink-300 border-pink-400/20',
            'dot': 'bg-pink-400',
            'ring': 'ring-pink-400/50',
            'glow': 'bg-pink-500/10',
        },
        'orange': {
            'pill': 'bg-orange-400/10 text-orange-300 border-orange-400/20',
            'dot': 'bg-orange-400',
            'ring': 'ring-orange-400/50',
            'glow': 'bg-orange-500/10',
        },
        'teal': {
            'pill': 'bg-teal-400/10 text-teal-300 border-teal-400/20',
            'dot': 'bg-teal-400',
            'ring': 'ring-teal-400/50',
            'glow': 'bg-teal-500/10',
        },
        'lime': {
            'pill': 'bg-lime-400/10 text-lime-300 border-lime-400/20',
            'dot': 'bg-lime-400',
            'ring': 'ring-lime-400/50',
            'glow': 'bg-lime-500/10',
        },
    }
    classes = color_map.get(color_name, color_map['blue'])
    return classes.get(variant, classes) if variant else classes


@register.filter
def category_vars(color_name):
    variables = {
        "blue": {"hex": "#60a5fa", "glow": "rgba(96,165,250,.12)"},
        "violet": {"hex": "#a78bfa", "glow": "rgba(167,139,250,.12)"},
        "emerald": {"hex": "#34d399", "glow": "rgba(52,211,153,.11)"},
        "amber": {"hex": "#fbbf24", "glow": "rgba(251,191,36,.11)"},
        "rose": {"hex": "#fb7185", "glow": "rgba(251,113,133,.11)"},
        "cyan": {"hex": "#22d3ee", "glow": "rgba(34,211,238,.11)"},
        "pink": {"hex": "#f472b6", "glow": "rgba(244,114,182,.11)"},
        "orange": {"hex": "#fb923c", "glow": "rgba(251,146,60,.11)"},
        "teal": {"hex": "#2dd4bf", "glow": "rgba(45,212,191,.11)"},
        "lime": {"hex": "#a3e635", "glow": "rgba(163,230,53,.10)"},
    }
    return variables.get(color_name, variables["blue"])


@register.simple_tag(takes_context=True)
def query_replace(context, **kwargs):
    """
    Return the current GET querystring with keys replaced/removed.
    """
    request = context['request']
    query_dict = parse_qs(request.META.get('QUERY_STRING', ''))

    for key, value in kwargs.items():
        if value is None:
            query_dict.pop(key, None)
        else:
            query_dict[key] = [str(value)]

    query_string = urlencode(query_dict, doseq=True)
    return f"?{query_string}" if query_string else ""


@register.filter
def render_post_body(body):
    from blogApp.markup import render_markdown

    return render_markdown(body)


@register.filter
def safe_url(value):
    if not value:
        return ""
    parsed = urlparse(str(value).strip())
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return ""
    if parsed.username or parsed.password:
        return ""
    return value
