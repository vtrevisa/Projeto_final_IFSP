from django.contrib import admin

from .models import (
    Event, Membership, Notification, ShoppingItem, ItemAssignment, MuralMessage,
)



@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "starts_at", "creator", "status")
    list_filter = ("status",)
    search_fields = ("code", "title", "location")
    readonly_fields = ("code", "created_at")


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("event", "user", "role", "attendance", "joined_at")
    list_filter = ("role", "attendance")
    search_fields = ("event__code", "user__email", "user__first_name")

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "event", "type", "is_read", "created_at")
    list_filter = ("type", "is_read")

@admin.register(ShoppingItem)
class ShoppingItemAdmin(admin.ModelAdmin):
    list_display = ("name", "event", "quantity", "unit", "is_purchased")
    list_filter = ("is_purchased",)
    search_fields = ("name", "event__code")


@admin.register(ItemAssignment)
class ItemAssignmentAdmin(admin.ModelAdmin):
    list_display = ("item", "user", "quantity")
    search_fields = ("item__name", "user__email")

@admin.register(MuralMessage)
class MuralMessageAdmin(admin.ModelAdmin):
    list_display = ("event", "author_name", "created_at", "edited_at")
    search_fields = ("content", "author_name", "event__code")
    readonly_fields = ("author_name", "created_at")
