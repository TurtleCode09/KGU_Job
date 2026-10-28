from django.contrib import admin
from .models import Application, ApplicationStatusHistory, SavedJob


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ['student', 'job', 'cv_source', 'status', 'applied_at']
    list_filter = ['status', 'cv_source']
    search_fields = ['student__full_name', 'job__title']


@admin.register(SavedJob)
class SavedJobAdmin(admin.ModelAdmin):
    list_display = ['student', 'job', 'saved_at']


@admin.register(ApplicationStatusHistory)
class ApplicationStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ['application', 'from_status', 'to_status', 'changed_by', 'changed_at']
    list_filter = ['to_status', 'changed_at']
    search_fields = ['application__student__full_name', 'application__job__title', 'changed_by__email']
    readonly_fields = ['application', 'from_status', 'to_status', 'note', 'changed_by', 'changed_at']
