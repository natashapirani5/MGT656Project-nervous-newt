from django.contrib import admin

from .models import AIGeneration, Availability, ItineraryItem, Membership, Trip

admin.site.register(Trip)
admin.site.register(Membership)
admin.site.register(ItineraryItem)
admin.site.register(Availability)


@admin.register(AIGeneration)
class AIGenerationAdmin(admin.ModelAdmin):
    list_display = ("user", "trip", "item_count", "created_at")
