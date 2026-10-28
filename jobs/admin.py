from django.contrib import admin
from .models import Job


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ['title', 'employer', 'location', 'job_type', 'status', 'reviewed_by', 'reviewed_at', 'created_at']
    list_filter = ['status', 'job_type']
    search_fields = ['title', 'employer__company_name']
    readonly_fields = ['reviewed_by', 'reviewed_at']
    filter_horizontal = ['skill_tags']
