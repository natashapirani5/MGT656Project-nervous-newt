"""Template helpers that give every form field the same Bootstrap styling (#52)."""

from django import forms, template

register = template.Library()

# Widgets that render their own list of options (styled in the template instead).
_CHOICE_LISTS = (forms.CheckboxSelectMultiple, forms.RadioSelect)


def field_kind(field):
    widget = field.field.widget
    if isinstance(widget, _CHOICE_LISTS):
        return "choices"
    if isinstance(widget, forms.CheckboxInput):
        return "checkbox"
    if isinstance(widget, forms.HiddenInput):
        return "hidden"
    return "input"


@register.filter
def styled(field):
    """Render a bound field with Bootstrap classes, keeping any classes it already has."""
    widget = field.field.widget
    kind = field_kind(field)
    if kind == "choices":
        return field
    if kind == "checkbox":
        css = "form-check-input"
    elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
        css = "form-select"
    else:
        css = "form-control"
    existing = widget.attrs.get("class", "")
    classes = [c for c in existing.split() if c not in {"form-control", "form-select"}]
    classes.insert(0, css)
    if field.errors:
        classes.append("is-invalid")
    attrs = {"class": " ".join(classes)}
    if field.errors:
        attrs["aria-invalid"] = "true"
    return field.as_widget(attrs=attrs)


@register.filter
def kind(field):
    return field_kind(field)
