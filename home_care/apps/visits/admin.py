from django.contrib import admin

from .models import Duty, DutyResult, Visit


@admin.register(Duty)
class DutyAdmin(admin.ModelAdmin):
    list_display = ("name", "duration")
    search_fields = ("name",)
    ordering = ("name",)


class DutyResultInline(admin.TabularInline):
    model = DutyResult
    extra = 0
    fields = ("duty", "status")
    # Validate the max-5 limit from the admin side as well
    max_num = 5


@admin.register(Visit)
class VisitAdmin(admin.ModelAdmin):
    list_display = ("number", "caregiver", "patient", "status", "start_date_time", "end_date_time", "deleted_at")
    list_select_related = ("caregiver", "patient")
    list_filter = ("status",)
    search_fields = ("number", "caregiver__username", "caregiver__first_name", "patient__username", "patient__first_name")
    date_hierarchy = "start_date_time"
    ordering = ("-start_date_time",)
    readonly_fields = ("number", "deleted_at")
    inlines = [DutyResultInline]

    fieldsets = (
        ("Identification", {"fields": ("number",)}),
        ("Participants", {"fields": ("caregiver", "patient")}),
        ("Schedule", {"fields": ("start_date_time", "end_date_time", "status")}),
        ("Details", {"fields": ("description",)}),
        ("Soft Delete", {"fields": ("deleted_at",), "classes": ("collapse",)}),
    )

    def get_queryset(self, request):
        # Admin shows all visits including soft-deleted ones
        return Visit.all_objects.select_related("caregiver", "patient")
