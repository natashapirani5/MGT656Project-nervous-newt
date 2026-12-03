import re

from django import forms
from django.db import transaction

from friends.models import friends_of

from .models import Availability, ItineraryItem, Membership, Trip

WISHLIST_DATALIST_ID = "wishlist-destinations"


def wishlist_destinations(user):
    """The user's wishlist as a list, split on commas, semicolons, or new lines."""
    profile = getattr(user, "profile", None)
    raw = profile.wishlist_destinations if profile else ""
    seen = []
    for part in re.split(r"[,;\n]", raw):
        name = part.strip()
        if name and name.lower() not in (s.lower() for s in seen):
            seen.append(name)
    return seen


class TripForm(forms.ModelForm):
    class Meta:
        model = Trip
        fields = ("destination", "start_date", "end_date", "description", "budget")
        labels = {
            "start_date": "Tentative start date",
            "end_date": "Tentative end date",
            "budget": "Budget (USD)",
        }
        widgets = {
            "destination": forms.TextInput(
                attrs={"class": "form-control", "list": WISHLIST_DATALIST_ID, "autocomplete": "off"}
            ),
            "start_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "end_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "budget": forms.NumberInput(attrs={"class": "form-control", "min": "0", "step": "1"}),
        }
        help_texts = {
            "destination": "Pick one from your wishlist or type any destination.",
        }

    def clean_destination(self):
        destination = self.cleaned_data["destination"].strip()
        if not destination:
            raise forms.ValidationError("Please enter a destination.")
        return destination

    def clean_budget(self):
        budget = self.cleaned_data.get("budget")
        if budget is not None and budget < 0:
            raise forms.ValidationError("Budget can't be negative.")
        return budget

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_date"), cleaned.get("end_date")
        if start and end and end < start:
            self.add_error("end_date", "The end date can't be before the start date.")
        return cleaned


class ItineraryItemForm(forms.ModelForm):
    """Add or edit one itinerary item. The date must fall within the trip's dates, if set."""

    class Meta:
        model = ItineraryItem
        fields = ("title", "date", "time", "location", "notes")
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "time": forms.TimeInput(attrs={"class": "form-control", "type": "time"}),
            "location": forms.TextInput(attrs={"class": "form-control"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }
        help_texts = {"time": "Optional."}
        error_messages = {
            "title": {"required": "Please enter a title."},
            "date": {"required": "Please pick a date."},
        }

    def __init__(self, *args, trip, **kwargs):
        super().__init__(*args, **kwargs)
        self.trip = trip
        # Let the phone/desktop date picker grey out days outside the trip.
        if trip.start_date:
            self.fields["date"].widget.attrs["min"] = trip.start_date.isoformat()
        if trip.end_date:
            self.fields["date"].widget.attrs["max"] = trip.end_date.isoformat()

    def clean_date(self):
        date = self.cleaned_data["date"]
        start, end = self.trip.start_date, self.trip.end_date
        if (start and date < start) or (end and date > end):
            if start and end:
                window = f"between {start:%b} {start.day} and {end:%b} {end.day}, {end.year}"
            elif start:
                window = f"on or after {start:%b} {start.day}, {start.year}"
            else:
                window = f"on or before {end:%b} {end.day}, {end.year}"
            raise forms.ValidationError(f"Pick a date {window}, during the trip.")
        return date


class ProposeRemovalForm(forms.Form):
    reason = forms.CharField(
        label="Why remove it?",
        help_text="The organizer sees this when deciding.",
        max_length=300,
        error_messages={"required": "Please say why you'd remove it."},
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )


class InviteForm(forms.Form):
    """Pick friends to invite. Only the organizer's accepted friends are valid choices."""

    friends = forms.ModelMultipleChoiceField(
        queryset=None,
        widget=forms.CheckboxSelectMultiple,
        error_messages={
            "required": "Pick at least one friend to invite.",
            "invalid_choice": "You can only invite your friends.",
            "invalid_pk_value": "You can only invite your friends.",
        },
    )

    def __init__(self, *args, organizer, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["friends"].queryset = friends_of(organizer)


class RespondForm(forms.Form):
    """One member's answer to a trip (#16): their RSVP and which trip days they can make.

    The form is always built from the signed-in user's own membership, and has no field
    that names a person, so it can only ever change that member's own answer.
    Organizers mark availability too, but have no RSVP to give (they're going).
    """

    AVAILABLE = "yes"
    NOT_AVAILABLE = "no"
    DAY_CHOICES = [(AVAILABLE, "Available"), (NOT_AVAILABLE, "Not available")]
    RSVP_CHOICES = [
        (Membership.Rsvp.YES.value, "Yes, I'm in"),
        (Membership.Rsvp.NO.value, "No, I can't make it"),
        (Membership.Rsvp.MAYBE.value, "Maybe"),
    ]
    RSVP_ERROR = "Pick Yes, No, or Maybe."

    rsvp = forms.ChoiceField(
        label="Are you coming?",
        choices=RSVP_CHOICES,
        widget=forms.RadioSelect,
        error_messages={"required": RSVP_ERROR, "invalid_choice": RSVP_ERROR},
    )
    rsvp_condition = forms.CharField(
        label="What does your Maybe depend on?",
        help_text="Needed if you pick Maybe. Everyone on the trip can see it.",
        required=False,
        max_length=300,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "e.g. only if it's under $800"}
        ),
    )

    def __init__(self, *args, membership, **kwargs):
        self.membership = membership
        self.days = membership.trip.days()
        initial = dict(kwargs.pop("initial", None) or {})
        if membership.rsvp != Membership.Rsvp.PENDING:
            initial.setdefault("rsvp", membership.rsvp)
        initial.setdefault("rsvp_condition", membership.rsvp_condition)
        saved = membership.availability.filter(date__in=self.days)
        for row in saved:
            answer = self.AVAILABLE if row.is_available else self.NOT_AVAILABLE
            initial.setdefault(self.day_field_name(row.date), answer)
        super().__init__(*args, initial=initial, **kwargs)

        if membership.is_organizer:
            del self.fields["rsvp"]
            del self.fields["rsvp_condition"]
        for day in self.days:
            self.fields[self.day_field_name(day)] = forms.ChoiceField(
                label=f"{day:%A, %B} {day.day}",
                choices=self.DAY_CHOICES,
                required=False,
                widget=forms.RadioSelect,
                error_messages={"invalid_choice": "Pick Available or Not available."},
            )

    @staticmethod
    def day_field_name(day):
        return f"day_{day.isoformat()}"

    @property
    def asks_rsvp(self):
        return "rsvp" in self.fields

    def day_fields(self):
        """[(date, bound field)] for each trip day, in order, for the template."""
        return [(day, self[self.day_field_name(day)]) for day in self.days]

    def clean(self):
        cleaned = super().clean()
        if not self.asks_rsvp:
            return cleaned
        rsvp = cleaned.get("rsvp")
        if rsvp == Membership.Rsvp.MAYBE and not cleaned.get("rsvp_condition"):
            self.add_error(
                "rsvp_condition",
                "Say what your Maybe depends on, e.g. “only if it's under $800”.",
            )
        elif rsvp in (Membership.Rsvp.YES, Membership.Rsvp.NO):
            # A condition only makes sense with Maybe; don't keep a stale one around.
            cleaned["rsvp_condition"] = ""
        return cleaned

    def save(self):
        membership = self.membership
        with transaction.atomic():
            if self.asks_rsvp:
                membership.rsvp = self.cleaned_data["rsvp"]
                membership.rsvp_condition = self.cleaned_data["rsvp_condition"]
                membership.save(update_fields=["rsvp", "rsvp_condition"])
            for day in self.days:
                answer = self.cleaned_data.get(self.day_field_name(day))
                if answer in (self.AVAILABLE, self.NOT_AVAILABLE):
                    Availability.objects.update_or_create(
                        membership=membership,
                        date=day,
                        defaults={"is_available": answer == self.AVAILABLE},
                    )
                else:
                    Availability.objects.filter(membership=membership, date=day).delete()
            # Answers for days no longer on the trip (the organizer moved the dates).
            membership.availability.exclude(date__in=self.days).delete()
        return membership
