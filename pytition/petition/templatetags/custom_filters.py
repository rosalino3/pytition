# petition/templatetags/custom_filters.py
import os
from django import template

register = template.Library()

@register.filter
def basename(value):
    """Return the base filename (e.g., from /path/to/file.pdf -> file.pdf)"""
    if hasattr(value, 'name'):
        return os.path.basename(value.name)
    return os.path.basename(str(value))