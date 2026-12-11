from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render

from friends.models import are_friends
from trips.models import Trip

from .forms import ProfileForm, SignUpForm
from .models import Profile

NOT_ALLOWED = "You can only see the travel profiles of your friends and people on a trip with you."


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Welcome! Tell us a bit about how you travel.")
        return redirect("profile")
    return render(request, "accounts/signup.html", {"form": form})


@login_required
def profile(request):
    profile_obj, _ = Profile.objects.get_or_create(user=request.user)
    form = ProfileForm(request.POST or None, instance=profile_obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile saved.")
        return redirect("profile")
    return render(request, "accounts/profile.html", {"form": form})


def shared_trips(viewer, other):
    """Trips both users are on (in any role, whatever their RSVP)."""
    return (
        Trip.objects.filter(memberships__user=viewer)
        .filter(memberships__user=other)
        .distinct()
        .order_by("start_date", "destination")
    )


@login_required
def traveler_profile(request, user_id):
    """Read-only travel profile of a friend or someone on a trip with you (#19).

    Everyone else, including ids that don't exist, gets the same 403 page, so the page
    can't be used to find out who has an account. Never shows an email address.
    """
    if user_id == request.user.pk:
        return redirect("profile")
    other = get_user_model().objects.filter(pk=user_id, is_active=True).first()
    if other is None:
        raise PermissionDenied(NOT_ALLOWED)
    is_friend = are_friends(request.user, other)
    trips = list(shared_trips(request.user, other))
    if not is_friend and not trips:
        raise PermissionDenied(NOT_ALLOWED)
    return render(
        request,
        "accounts/traveler_profile.html",
        {
            "other": other,
            "other_profile": getattr(other, "profile", None),
            "is_friend": is_friend,
            "shared_trips": trips,
        },
    )
