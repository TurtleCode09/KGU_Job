from django.urls import path
from . import views

urlpatterns = [
    path('apply/<int:job_pk>/', views.apply_job_view, name='apply_job'),
    path('my-applications/', views.my_applications_view, name='my_applications'),
    path('saved-jobs/', views.saved_jobs_view, name='saved_jobs'),
    path('job/<int:job_pk>/applications/', views.job_applications_view, name='job_applications'),
    path('application/<int:pk>/online-cv/', views.application_online_cv_view, name='application_online_cv'),
    path('application/<int:pk>/status/', views.update_application_status_view, name='update_application_status'),
    path('save/<int:job_pk>/', views.toggle_save_job_view, name='toggle_save_job'),
]
