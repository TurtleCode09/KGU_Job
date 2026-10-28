from functools import wraps

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from django.views.decorators.http import require_POST
from datetime import timedelta
from accounts.models import User, Student, Employer
from jobs.models import Job
from applications.models import Application


def admin_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('login')
        if not hasattr(request.user, 'role') or request.user.role != 'admin':
            messages.error(request, 'Bạn không có quyền truy cập trang này.')
            return redirect('login')
        return view_func(request, *args, **kwargs)
    return wrapper


@admin_required
def dashboard_view(request):
    week_start = timezone.now() - timedelta(days=7)
    stats = {
        'total_users': User.objects.count(),
        'students': User.objects.filter(role='student').count(),
        'employers': User.objects.filter(role='employer').count(),
        'admins': User.objects.filter(role='admin').count(),
        'unverified': User.objects.filter(is_verified=False).count(),
        'banned': User.objects.filter(is_banned=True).count(),
        'active_jobs': Job.objects.filter(status='active').count(),
        'pending_jobs': Job.objects.filter(status='pending').count(),
        'total_companies': Employer.objects.count(),
        'verified_companies': Employer.objects.filter(is_verified=True).count(),
        'total_applications': Application.objects.count(),
        'this_week_applications': Application.objects.filter(applied_at__gte=week_start).count(),
    }
    pending_jobs = Job.objects.filter(status='pending').select_related('employer')[:5]
    recent_users = User.objects.order_by('-created_at')[:5]
    return render(request, 'admin_panel/dashboard.html', {'stats': stats, 'pending_jobs': pending_jobs, 'recent_users': recent_users})


@admin_required
def manage_users_view(request):
    users = User.objects.all().order_by('-created_at')
    role_filter = request.GET.get('role', '')
    search = request.GET.get('q', '')
    if role_filter:
        users = users.filter(role=role_filter)
    if search:
        users = users.filter(email__icontains=search)
    return render(request, 'admin_panel/users.html', {'users': users, 'role_filter': role_filter, 'search': search})


@admin_required
@require_POST
def toggle_ban_user_view(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.pk == request.user.pk:
        messages.error(request, 'Bạn không thể tự khóa tài khoản quản trị đang sử dụng.')
        return redirect('admin_users')

    user.is_banned = not user.is_banned
    user.is_active = not user.is_banned
    user.save(update_fields=['is_banned', 'is_active', 'updated_at'])
    action = 'Khóa' if user.is_banned else 'Mở khóa'
    messages.success(request, f'{action} tài khoản {user.email} thành công!')
    return redirect('admin_users')


@admin_required
def manage_jobs_admin_view(request):
    jobs = Job.objects.all().select_related('employer').order_by('-created_at')
    status_filter = request.GET.get('status', '')
    if status_filter:
        jobs = jobs.filter(status=status_filter)
    return render(request, 'admin_panel/jobs.html', {'jobs': jobs, 'status_filter': status_filter})


@admin_required
@require_POST
def approve_job_view(request, pk):
    job = get_object_or_404(Job, pk=pk)
    if job.status != 'pending':
        messages.error(request, 'Chỉ có thể duyệt hoặc từ chối tin đang chờ duyệt.')
        return redirect('admin_jobs')

    action = request.POST.get('action')
    if action == 'approve':
        job.status = 'active'
        job.rejection_reason = ''
        job.reviewed_by = request.user
        job.reviewed_at = timezone.now()
        job.save(update_fields=['status', 'rejection_reason', 'reviewed_by', 'reviewed_at'])
        messages.success(request, f'Đã duyệt tin tuyển dụng "{job.title}".')
    elif action == 'reject':
        reason = request.POST.get('rejection_reason', '').strip()
        if not reason:
            messages.error(request, 'Vui lòng nhập lý do từ chối tin tuyển dụng.')
            return redirect('admin_jobs')
        job.status = 'rejected'
        job.rejection_reason = reason
        job.reviewed_by = request.user
        job.reviewed_at = timezone.now()
        job.save(update_fields=['status', 'rejection_reason', 'reviewed_by', 'reviewed_at'])
        messages.warning(request, f'Đã từ chối tin tuyển dụng "{job.title}".')
    else:
        messages.error(request, 'Hành động duyệt tin không hợp lệ.')
    return redirect('admin_jobs')


@admin_required
def manage_students_view(request):
    students = Student.objects.select_related('user').order_by('-user__created_at')
    search = request.GET.get('q', '')
    major = request.GET.get('major', '')
    if search:
        students = students.filter(Q(full_name__icontains=search) | Q(user__email__icontains=search))
    if major:
        students = students.filter(major__icontains=major)
    majors = Student.objects.values_list('major', flat=True).distinct().exclude(major='')
    return render(request, 'admin_panel/students.html', {
        'students': students, 'search': search, 'major': major, 'majors': majors
    })


@admin_required
def student_detail_view(request, pk):
    student = get_object_or_404(Student, pk=pk)
    applications = student.applications.select_related('job', 'job__employer').order_by('-applied_at')
    return render(request, 'admin_panel/student_detail.html', {
        'student': student, 'applications': applications
    })


@admin_required
def manage_employers_view(request):
    employers = Employer.objects.select_related('user').annotate(
        job_count=Count('jobs', distinct=True),
        app_count=Count('jobs__applications', distinct=True)
    ).order_by('-user__created_at')
    search = request.GET.get('q', '')
    verified = request.GET.get('verified', '')
    if search:
        employers = employers.filter(Q(company_name__icontains=search) | Q(user__email__icontains=search))
    if verified == '1':
        employers = employers.filter(is_verified=True)
    elif verified == '0':
        employers = employers.filter(is_verified=False)
    return render(request, 'admin_panel/employers.html', {
        'employers': employers, 'search': search, 'verified': verified
    })


@admin_required
def employer_detail_view(request, pk):
    employer = get_object_or_404(Employer, pk=pk)
    jobs = employer.jobs.annotate(app_count=Count('applications')).order_by('-created_at')
    return render(request, 'admin_panel/employer_detail.html', {
        'employer': employer, 'jobs': jobs
    })


@admin_required
@require_POST
def toggle_verify_employer_view(request, pk):
    employer = get_object_or_404(Employer, pk=pk)
    with transaction.atomic():
        employer.is_verified = not employer.is_verified
        employer.save(update_fields=['is_verified'])
        employer.user.is_verified = employer.is_verified
        employer.user.save(update_fields=['is_verified', 'updated_at'])
    action = 'Xác minh' if employer.is_verified else 'Hủy xác minh'
    messages.success(request, f'{action} doanh nghiệp {employer.company_name} thành công!')
    return redirect('admin_employers')


@admin_required
def statistics_view(request):
    now = timezone.now()
    try:
        days = int(request.GET.get('days', 30))
    except (TypeError, ValueError):
        days = 30
    days = max(1, min(days, 365))
    start_date = now - timedelta(days=days)
    
    stats = {
        'new_users': User.objects.filter(created_at__gte=start_date).count(),
        'new_jobs': Job.objects.filter(created_at__gte=start_date).count(),
        'new_applications': Application.objects.filter(applied_at__gte=start_date).count(),
        'active_jobs': Job.objects.filter(status='active').count(),
        'total_users': User.objects.count(),
        'total_applications': Application.objects.count(),
    }
    
    # Jobs by type
    jobs_by_type = Job.objects.values('job_type').annotate(count=Count('id'))
    
    # Top employers
    top_employers = Employer.objects.annotate(job_count=Count('jobs')).order_by('-job_count')[:5]
    
    return render(request, 'admin_panel/statistics.html', {
        'stats': stats, 'days': days,
        'jobs_by_type': jobs_by_type,
        'top_employers': top_employers,
    })
