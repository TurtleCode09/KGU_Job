from pathlib import Path

from django.utils import timezone

from django.http import Http404
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.decorators.http import require_POST
from .models import Application, ApplicationStatusHistory, SavedJob
from jobs.models import Job
from accounts.models import CVProfile, Employer, Student


MAX_CV_SIZE = 5 * 1024 * 1024
ALLOWED_CV_EXTENSIONS = {'.pdf', '.doc', '.docx'}


def is_valid_cv_file(cv_file):
    if not cv_file:
        return True
    extension = Path(cv_file.name).suffix.lower()
    return extension in ALLOWED_CV_EXTENSIONS and cv_file.size <= MAX_CV_SIZE


@login_required
def apply_job_view(request, job_pk):
    if request.user.role != 'student':
        messages.error(request, 'Chỉ sinh viên mới có thể ứng tuyển.')
        return redirect('job_detail', pk=job_pk)
    
    job = get_object_or_404(Job, pk=job_pk, status='active')
    student = get_object_or_404(Student, user=request.user)
    
    if Application.objects.filter(student=student, job=job).exists():
        messages.warning(request, 'Bạn đã ứng tuyển vị trí này rồi!')
        return redirect('job_detail', pk=job_pk)

    if job.deadline and job.deadline < timezone.localdate():
        messages.error(request, 'Tin tuyển dụng này đã hết hạn nộp hồ sơ.')
        return redirect('job_detail', pk=job_pk)

    if job.is_full():
        messages.error(request, 'Vị trí này đã tuyển đủ số lượng.')
        return redirect('job_detail', pk=job_pk)
    
    has_online_cv = CVProfile.objects.filter(student=student).exists()
    
    if request.method == 'POST':
        cover_letter = request.POST.get('cover_letter', '').strip()
        cv_type = request.POST.get('cv_type', 'upload')

        if cv_type == 'online':
            if not has_online_cv:
                messages.error(request, 'CV trực tuyến không tồn tại. Vui lòng tạo CV trước khi ứng tuyển.')
                return render(request, 'applications/apply.html', {
                    'job': job,
                    'student': student,
                    'has_online_cv': has_online_cv,
                    'cover_letter': cover_letter,
                })
            cv_file = None
            cv_source = 'online'
        elif cv_type == 'profile_cv':
            if not student.cv_file:
                messages.error(request, 'Bạn chưa tải CV lên hồ sơ.')
                return render(request, 'applications/apply.html', {
                    'job': job,
                    'student': student,
                    'has_online_cv': has_online_cv,
                    'cover_letter': cover_letter,
                })
            cv_file = student.cv_file
            cv_source = 'profile'
        elif cv_type == 'upload':
            cv_file = request.FILES.get('cv_file')
            cv_source = 'upload'
            if not cv_file:
                messages.error(request, 'Vui lòng chọn file CV để tải lên.')
                return render(request, 'applications/apply.html', {
                    'job': job,
                    'student': student,
                    'has_online_cv': has_online_cv,
                    'cover_letter': cover_letter,
                })
        else:
            messages.error(request, 'Hình thức nộp CV không hợp lệ.')
            return render(request, 'applications/apply.html', {
                'job': job,
                'student': student,
                'has_online_cv': has_online_cv,
                'cover_letter': cover_letter,
            })

        if not is_valid_cv_file(cv_file):
            messages.error(request, 'CV chỉ hỗ trợ PDF, DOC, DOCX và không được vượt quá 5MB.')
            return render(request, 'applications/apply.html', {
                'job': job,
                'student': student,
                'has_online_cv': has_online_cv,
                'cover_letter': cover_letter,
            })

        with transaction.atomic():
            # Khóa dòng job để 2 người không cùng chiếm vị trí cuối cùng
            locked_job = Job.objects.select_for_update().get(pk=job.pk)
            if locked_job.is_full():
                messages.error(request, 'Rất tiếc, vị trí này vừa tuyển đủ số lượng.')
                return redirect('job_detail', pk=job_pk)
            Application.objects.create(
                student=student,
                job=job,
                cover_letter=cover_letter,
                cv_file=cv_file,
                cv_source=cv_source,
            )
        messages.success(request, f'Ứng tuyển thành công vào vị trí "{job.title}"!')
        return redirect('my_applications')
    
    return render(request, 'applications/apply.html', {
        'job': job, 'student': student, 'has_online_cv': has_online_cv,
    })



APPLICATION_STAGES = [
    ('pending', 'Đã nộp'),
    ('reviewing', 'Đang xem xét'),
    ('interview', 'Phỏng vấn'),
    ('result', 'Kết quả'),
]
STATUS_STAGE = {'pending': 0, 'reviewing': 1, 'interview': 2, 'accepted': 3, 'rejected': 3}


def build_application_steps(application):
    """Tiến trình 4 bước của một đơn: bước đã qua, bước hiện tại, bước chưa tới; kèm ngày đổi trạng thái nếu có."""
    stage = STATUS_STAGE.get(application.status, 0)
    dates = {0: application.applied_at}
    for item in sorted(application.status_history.all(), key=lambda h: h.changed_at):
        index = STATUS_STAGE.get(item.to_status)
        if index is not None and index not in dates:
            dates[index] = item.changed_at
    steps = []
    for index, (_, label) in enumerate(APPLICATION_STAGES):
        if index == 3 and application.status in ('accepted', 'rejected'):
            label = 'Chấp nhận' if application.status == 'accepted' else 'Từ chối'
        if index < stage:
            state = 'done'
        elif index == stage:
            state = application.status if index == 3 else 'current'
        else:
            state = 'todo'
        steps.append({'label': label, 'date': dates.get(index) if index <= stage else None, 'state': state})
    return steps


@login_required
def my_applications_view(request):
    if request.user.role != 'student':
        return redirect('home')
    student = get_object_or_404(Student, user=request.user)
    all_applications = list(
        student.applications.select_related('job', 'job__employer').prefetch_related('status_history')
    )
    counts = {'all': len(all_applications), 'pending': 0, 'reviewing': 0, 'interview': 0, 'accepted': 0, 'rejected': 0}
    for application in all_applications:
        counts[application.status] = counts.get(application.status, 0) + 1
    # Tab "Chờ xem xét" gom cả đơn đang được xem xét để các tab cộng lại đúng tổng số đơn.
    counts['pending'] += counts['reviewing']
    current = request.GET.get('status', '')
    if current in ('pending', 'interview', 'accepted', 'rejected'):
        wanted = ('pending', 'reviewing') if current == 'pending' else (current,)
        applications = [a for a in all_applications if a.status in wanted]
    else:
        current = ''
        applications = all_applications
    for application in applications:
        application.steps = build_application_steps(application)
    return render(request, 'applications/my_applications.html', {
        'applications': applications,
        'counts': counts,
        'current_status': current,
    })


@login_required
def saved_jobs_view(request):
    if request.user.role != 'student':
        return redirect('home')
    student = get_object_or_404(Student, user=request.user)
    saved_jobs = list(student.saved_jobs.select_related('job', 'job__employer').filter(job__status='active'))
    applied_ids = set(student.applications.values_list('job_id', flat=True))
    today = timezone.localdate()
    for saved in saved_jobs:
        deadline = saved.job.deadline
        saved.days_left = (deadline - today).days if deadline else None
        saved.expired = bool(deadline and deadline < today)
        saved.applied = saved.job_id in applied_ids
    # còn hạn: hạn gần nhất lên trước; tin không giới hạn hạn nộp ở giữa; tin đã hết hạn xuống cuối
    saved_jobs.sort(key=lambda s: (s.expired, s.job.deadline is None, s.job.deadline or today))
    suggested = []
    if not saved_jobs:
        saved_ids = set(student.saved_jobs.values_list('job_id', flat=True))
        suggested = list(
            Job.objects.filter(status='active').exclude(pk__in=saved_ids).exclude(pk__in=applied_ids)
            .select_related('employer').order_by('-created_at')[:3]
        )
    return render(request, 'applications/saved_jobs.html', {
        'saved_jobs': saved_jobs,
        'suggested_jobs': suggested,
    })


@login_required
def job_applications_view(request, job_pk):
    if request.user.role != 'employer':
        return redirect('home')
    employer = get_object_or_404(Employer, user=request.user)
    if not employer.is_verified:
        messages.warning(request, 'Tài khoản doanh nghiệp cần được xác minh để xem ứng viên.')
        return redirect('manage_jobs')
    job = get_object_or_404(Job, pk=job_pk, employer=employer)
    applications = job.applications.select_related('student', 'student__user').all()
    return render(request, 'applications/job_applications.html', {'job': job, 'applications': applications})


@login_required
def application_online_cv_view(request, pk):
    application = get_object_or_404(
        Application.objects.select_related('student', 'student__user', 'job', 'job__employer'),
        pk=pk,
    )
    if application.cv_source != 'online':
        raise Http404('Đơn ứng tuyển không sử dụng CV trực tuyến.')

    is_owner = request.user.role == 'student' and application.student.user_id == request.user.pk
    is_employer = (
        request.user.role == 'employer'
        and application.job.employer.user_id == request.user.pk
        and application.job.employer.is_verified
    )
    is_admin = request.user.role == 'admin'
    if not (is_owner or is_employer or is_admin):
        raise Http404('Không tìm thấy CV.')

    cv = get_object_or_404(CVProfile, student=application.student)
    return render(request, 'accounts/cv_preview.html', {
        'student': application.student,
        'cv': cv,
        'experiences': cv.experiences.all(),
        'educations': cv.educations.all(),
        'certifications': cv.certifications.all(),
        'readonly_application': application,
    })


@login_required
@require_POST
def update_application_status_view(request, pk):
    if request.user.role != 'employer':
        return redirect('home')
    employer = get_object_or_404(Employer, user=request.user)
    if not employer.is_verified:
        messages.warning(request, 'Tài khoản doanh nghiệp cần được xác minh để cập nhật ứng viên.')
        return redirect('manage_jobs')
    application = get_object_or_404(Application, pk=pk, job__employer=employer)

    new_status = request.POST.get('status')
    if new_status in dict(Application.STATUS_CHOICES):
        with transaction.atomic():
            # Khóa dòng tin tuyển dụng để 2 lần bấm "Chấp nhận" cùng lúc không vượt số lượng
            job = Job.objects.select_for_update().get(pk=application.job_id)
            application = Application.objects.get(pk=application.pk)
            old_status = application.status
            old_note = application.note
            note = request.POST.get('note', '').strip()[:2000]

            if new_status == 'accepted' and old_status != 'accepted' and job.is_full():
                messages.error(
                    request,
                    f'Vị trí này đã tuyển đủ {job.slots}/{job.slots} người, không thể chấp nhận thêm.',
                )
                return redirect('job_applications', job_pk=job.pk)

            application.status = new_status
            application.note = note
            application.save(update_fields=['status', 'note', 'updated_at'])
            if old_status != new_status or old_note != note:
                ApplicationStatusHistory.objects.create(
                    application=application,
                    from_status=old_status,
                    to_status=new_status,
                    note=note,
                    changed_by=request.user,
                )
        if new_status == 'accepted' and old_status != 'accepted':
            messages.success(
                request,
                f'Đã chấp nhận ứng viên. Còn {Job.objects.get(pk=job.pk).get_slots_remaining()}/{job.slots} vị trí.',
            )
        else:
            messages.success(request, 'Cập nhật trạng thái ứng tuyển thành công!')
    else:
        messages.error(request, 'Trạng thái ứng tuyển không hợp lệ.')
    return redirect('job_applications', job_pk=application.job.pk)


@login_required
@require_POST
def toggle_save_job_view(request, job_pk):
    if request.user.role != 'student':
        return redirect('job_detail', pk=job_pk)
    student = get_object_or_404(Student, user=request.user)
    job = get_object_or_404(Job, pk=job_pk, status='active')
    saved, created = SavedJob.objects.get_or_create(student=student, job=job)
    if not created:
        saved.delete()
        messages.info(request, 'Đã bỏ lưu công việc.')
    else:
        messages.success(request, 'Đã lưu công việc vào danh sách yêu thích.')
    return redirect('job_detail', pk=job_pk)
