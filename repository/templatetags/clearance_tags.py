from django import template

register = template.Library()

@register.filter(name='has_reviewer_clearance')
def has_reviewer_clearance(user):
    """
    Checks if the user has active reviewer parameters or administrative clearance.
    """
    if not user.is_authenticated:
        return False
        
    profile = getattr(user, 'facultyprofile', None)
    if profile and (profile.is_reviewer or user.is_staff):
        return True
        
    return False

@register.filter(name='blur_if_basic')
def blur_if_basic(is_reviewer):
    """
    Returns an inline CSS string to blur elements and block mouse interactions 
    if the user lacks active reviewer clearance.
    """
    if not is_reviewer:
        return "filter: blur(6px); pointer-events: none; user-select: none; opacity: 0.6;"
    return ""