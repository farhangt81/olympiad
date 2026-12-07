from django import template

from olympiad.portal_assets import portal_entry

register = template.Library()
register.simple_tag(portal_entry)
