from django.http import HttpResponse
from django.template.loader import render_to_string
import json


def render_htmx(request, full_template, partial_template, context=None, status=200):
    """
    Render partial template for HTMX requests, full template otherwise.
    Only returns partial for HTMX non-boosted requests.
    """
    if context is None:
        context = {}

    if request.htmx and not request.htmx.boosted:
        content = render_to_string(partial_template, context, request=request)
    else:
        content = render_to_string(full_template, context, request=request)

    response = HttpResponse(content, status=status)
    response['Vary'] = 'HX-Request'
    return response


def htmx_toast(response, message, level="success"):
    """
    Add HX-Trigger header to show a toast notification.
    Merges with existing HX-Trigger header if present.
    """
    existing_trigger = response.get('HX-Trigger', None)
    toast_data = {"showToast": {"message": message, "type": level}}

    if existing_trigger:
        try:
            if isinstance(existing_trigger, str):
                existing_data = json.loads(existing_trigger)
            else:
                existing_data = existing_trigger
            existing_data.update(toast_data)
            trigger_json = json.dumps(existing_data)
        except (json.JSONDecodeError, TypeError):
            trigger_json = json.dumps(toast_data)
    else:
        trigger_json = json.dumps(toast_data)

    response['HX-Trigger'] = trigger_json
    return response


def htmx_redirect(url):
    """
    Return an HttpResponse with HX-Redirect header for HTMX navigation.
    """
    response = HttpResponse()
    response['HX-Redirect'] = url
    return response
