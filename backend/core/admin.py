from django.contrib import admin
from django.utils import timezone

from .models import Condolence, Contact, PublicNote, ReleaseEvent, Report, User, VaultEntry

for m in (User, VaultEntry, Contact, ReleaseEvent):
    admin.site.register(m)


@admin.register(PublicNote)
class PublicNoteAdmin(admin.ModelAdmin):
    """Takedown after a report. The note stays in the database for appeals; the memorial page says it was removed."""
    list_display = ("owner", "released_at", "removed_at")
    list_filter = ("removed_at",)
    list_select_related = ("owner",)
    search_fields = ("owner__handle", "owner__email")
    actions = ("take_down", "restore")

    @admin.action(description="Take down memorial page")
    def take_down(self, req, qs):
        qs.update(removed_at=timezone.now())

    @admin.action(description="Restore memorial page")
    def restore(self, req, qs):
        qs.update(removed_at=None)


@admin.register(Condolence)
class CondolenceAdmin(admin.ModelAdmin):
    list_display = ("note", "author", "created_at", "hidden")
    list_filter = ("hidden",)
    list_select_related = ("note__owner", "author")
    actions = ("hide", "unhide")

    @admin.action(description="Hide condolence")
    def hide(self, req, qs):
        qs.update(hidden=True)

    @admin.action(description="Show condolence")
    def unhide(self, req, qs):
        qs.update(hidden=False)


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    """Reports from the app and the web. Take the page down from Public notes, then record the outcome here."""
    list_display = ("note", "reason", "created_at", "resolved_at")
    list_filter = ("reason", "resolved_at")
    list_select_related = ("note__owner",)
    readonly_fields = ("note", "reason", "detail", "created_at")
