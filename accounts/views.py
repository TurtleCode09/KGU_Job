from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseRedirect
from django.template.loader import get_template
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify
from django.views.decorators.http import require_POST
from pathlib import Path
import logging
import random
import secrets
from datetime import timedelta
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from .forms import (
    LoginForm, RegisterForm, StudentProfileForm, EmployerProfileForm,
    CVProfileForm, CVExperienceForm, CVEducationForm, CVCertificationForm,
)
from .models import User, Student, Employer, CVProfile, CVExperience, CVEducation, CVCertification

logger = logging.getLogger(__name__)


def get_client_ip(request):
    """Lấy địa chỉ IP thực tế của client từ request"""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR', '')
    return ip or '127.0.0.1'


def is_internal_network_ip(ip_str):
    """
    Kiểm tra xem IP có thuộc mạng nội bộ của trường KGU hoặc IP được cấp phép hay không.
    Nhằm kiểm soát chặt chẽ tính xác thực của tin tuyển dụng từ Doanh nghiệp.
    """
    if not ip_str:
        return False, "Không xác định được địa chỉ IP"
    if ip_str in ('127.0.0.1', '::1', 'localhost'):
        return True, "Mạng cục bộ (Localhost)"
    try:
        ip_obj = ipaddress.ip_address(ip_str)
        if ip_obj.is_private or ip_obj.is_loopback:
            return True, f"Mạng nội bộ trường ({ip_str})"

        allowed_ips = getattr(settings, 'KGU_ALLOWED_EMPLOYER_IPS', [])
        for allowed in allowed_ips:
            if ip_obj in ipaddress.ip_network(allowed, strict=False):
                return True, f"Mạng được cấp phép ({ip_str})"
    except ValueError:
        return False, f"Địa chỉ IP không hợp lệ ({ip_str})"

    return False, f"Ngoài mạng nội bộ ({ip_str})"


def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    next_url = request.GET.get('next') or request.POST.get('next', '')

    if request.method == 'POST':
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            if user.is_banned:
                messages.error(request, 'Tài khoản của bạn đã bị khóa. Vui lòng liên hệ ban quản trị.')
                return render(request, 'accounts/login.html', {'form': form, 'next': next_url})

            remember_me = request.POST.get('remember_me')
            if remember_me:
                request.session.set_expiry(1209600)  # 2 tuần
            else:
                request.session.set_expiry(0)  # Đóng trình duyệt là hết hạn

            login(request, user)
            messages.success(request, f'Chào mừng bạn trở lại!')

            if next_url and url_has_allowed_host_and_scheme(
                url=next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)

            if user.role == 'admin':
                return redirect('admin_dashboard')
            elif user.role == 'employer':
                return redirect('manage_jobs')
            return redirect('home')
        else:
            messages.error(request, 'Email hoặc mật khẩu không chính xác!')
    else:
        form = LoginForm(request)

    return render(request, 'accounts/login.html', {
        'form': form,
        'next': next_url,
    })


@require_POST
def logout_view(request):
    logout(request)
    return redirect('login')


def register_view(request):
    if request.user.is_authenticated:
        return redirect('home')
    
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
                role = user.role
                full_name = form.cleaned_data.get('full_name', '')
                phone = form.cleaned_data.get('phone', '')

                if role == 'student':
                    Student.objects.create(
                        user=user,
                        full_name=full_name,
                        phone=phone,
                    )
                else:
                    Employer.objects.create(
                        user=user,
                        company_name=form.cleaned_data['company_name'],
                        industry=form.cleaned_data.get('industry', ''),
                        address=form.cleaned_data.get('address', ''),
                        contact_person=full_name,
                        phone=phone,
                    )
            
            login(request, user)
            messages.success(request, 'Tạo tài khoản thành công! Chào mừng bạn đến với WEBSITE TÌM KIẾM VIỆC LÀM SINH VIÊN KGU.')
            if role == 'employer':
                return redirect('manage_jobs')
            return redirect('home')
        else:
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, error)
    else:
        form = RegisterForm()
    
    return render(request, 'accounts/register.html', {'form': form})


@login_required
def profile_view(request):
    user = request.user
    if user.role == 'student':
        profile, _ = Student.objects.get_or_create(user=user, defaults={'full_name': user.email.split('@')[0]})
        if request.method == 'POST':
            form = StudentProfileForm(request.POST, request.FILES, instance=profile)
            if form.is_valid():
                form.save()
                messages.success(request, 'Cập nhật hồ sơ thành công!')
                return redirect('profile')
        else:
            form = StudentProfileForm(instance=profile)
        # Kiểm tra xem đã tạo CV trực tuyến chưa
        has_cv = CVProfile.objects.filter(student=profile).exists()
        for field in form.fields.values():
            field.widget.attrs['class'] = 'sp-input'
        completion, missing = profile.profile_completion(has_online_cv=has_cv)
        return render(request, 'accounts/student_profile.html', {
            'form': form, 'profile': profile, 'has_cv': has_cv,
            'completion': completion, 'missing_fields': missing,
        })
    
    elif user.role == 'employer':
        profile, _ = Employer.objects.get_or_create(user=user, defaults={'company_name': user.email.split('@')[0]})
        if request.method == 'POST':
            form = EmployerProfileForm(request.POST, request.FILES, instance=profile)
            if form.is_valid():
                form.save()
                messages.success(request, 'Cập nhật thông tin công ty thành công!')
                return redirect('profile')
        else:
            form = EmployerProfileForm(instance=profile)
        return render(request, 'accounts/employer_profile.html', {'form': form, 'profile': profile})

    elif user.role == 'admin':
        if request.method == 'POST':
            form = PasswordChangeForm(user, request.POST)
            if form.is_valid():
                form.save()
                update_session_auth_hash(request, form.user)  # giữ đăng nhập sau khi đổi mật khẩu
                messages.success(request, 'Đổi mật khẩu thành công!')
                return redirect('profile')
        else:
            form = PasswordChangeForm(user)
        for field in form.fields.values():
            field.widget.attrs['class'] = 'input-modern'
        return render(request, 'accounts/admin_profile.html', {'form': form})

    return redirect('home')


# ===== CV BUILDER VIEWS =====

def _cv_back(tab):
    """Quay lại trình tạo CV và mở đúng tab vừa thao tác."""
    return HttpResponseRedirect(reverse('cv_builder') + '#' + tab)


# (tiền tố action, model, form, tiền tố form, tên hiển thị, tab)
CV_EDIT_ACTIONS = [
    ('edit_exp_', CVExperience, CVExperienceForm, 'exp', 'kinh nghiệm làm việc', 'tab-experience'),
    ('edit_edu_', CVEducation, CVEducationForm, 'edu', 'học vấn', 'tab-education'),
    ('edit_cert_', CVCertification, CVCertificationForm, 'cert', 'chứng chỉ', 'tab-skills'),
]


@login_required
def cv_builder_view(request):
    """Trang xây dựng CV trực tuyến"""
    if request.user.role != 'student':
        messages.error(request, 'Chỉ sinh viên mới có thể tạo CV trực tuyến.')
        return redirect('home')

    student = get_object_or_404(Student, user=request.user)
    cv, _ = CVProfile.objects.get_or_create(student=student)

    active_tab = ''
    bound_edit_forms = {}  # (tiền tố form, pk) -> form đang có lỗi

    if request.method == 'POST':
        action = request.POST.get('action', '')

        # Xóa kinh nghiệm / học vấn / chứng chỉ (luôn lọc theo CV của chính người dùng)
        if action.startswith('delete_exp_'):
            CVExperience.objects.filter(pk=action.replace('delete_exp_', ''), cv=cv).delete()
            messages.success(request, 'Đã xóa kinh nghiệm.')
            return _cv_back('tab-experience')

        if action.startswith('delete_edu_'):
            CVEducation.objects.filter(pk=action.replace('delete_edu_', ''), cv=cv).delete()
            messages.success(request, 'Đã xóa học vấn.')
            return _cv_back('tab-education')

        if action.startswith('delete_cert_'):
            CVCertification.objects.filter(pk=action.replace('delete_cert_', ''), cv=cv).delete()
            messages.success(request, 'Đã xóa chứng chỉ.')
            return _cv_back('tab-skills')

        # Sửa một mục đã thêm
        handled = False
        for act_prefix, model, form_cls, form_prefix, label, tab in CV_EDIT_ACTIONS:
            if action.startswith(act_prefix):
                handled = True
                active_tab = tab
                pk = action[len(act_prefix):]
                if not pk.isdigit():
                    raise Http404
                obj = get_object_or_404(model, pk=pk, cv=cv)
                edit_form = form_cls(request.POST, instance=obj, prefix=f'{form_prefix}{obj.pk}')
                if edit_form.is_valid():
                    edit_form.save()
                    messages.success(request, f'Đã cập nhật {label}!')
                    return _cv_back(tab)
                bound_edit_forms[(form_prefix, obj.pk)] = edit_form
                messages.error(request, f'Vui lòng kiểm tra lại thông tin {label}.')
                break

        if handled:
            pass
        # Thêm kinh nghiệm
        elif action == 'add_experience':
            exp_form = CVExperienceForm(request.POST)
            if exp_form.is_valid():
                exp = exp_form.save(commit=False)
                exp.cv = cv
                exp.save()
                messages.success(request, 'Đã thêm kinh nghiệm làm việc!')
                return _cv_back('tab-experience')
            else:
                messages.error(request, 'Vui lòng điền đầy đủ thông tin kinh nghiệm.')
                active_tab = 'tab-experience'

        # Thêm học vấn
        elif action == 'add_education':
            edu_form = CVEducationForm(request.POST)
            if edu_form.is_valid():
                edu = edu_form.save(commit=False)
                edu.cv = cv
                edu.save()
                messages.success(request, 'Đã thêm thông tin học vấn!')
                return _cv_back('tab-education')
            else:
                messages.error(request, 'Vui lòng điền đầy đủ thông tin học vấn.')
                active_tab = 'tab-education'

        # Thêm chứng chỉ
        elif action == 'add_certification':
            cert_form = CVCertificationForm(request.POST)
            if cert_form.is_valid():
                cert = cert_form.save(commit=False)
                cert.cv = cv
                cert.save()
                messages.success(request, 'Đã thêm chứng chỉ!')
                return _cv_back('tab-skills')
            else:
                messages.error(request, 'Vui lòng điền đầy đủ thông tin chứng chỉ.')
                active_tab = 'tab-skills'

        # Lưu thông tin tổng quan
        else:
            profile_form = CVProfileForm(request.POST, instance=cv)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, 'Đã lưu thông tin CV!')
                return redirect('cv_builder')

    def with_edit_forms(queryset, form_cls, form_prefix):
        """Gắn form sửa (đã điền sẵn dữ liệu) vào từng mục."""
        items = list(queryset)
        for item in items:
            bound = bound_edit_forms.get((form_prefix, item.pk))
            item.edit_form = bound or form_cls(instance=item, prefix=f'{form_prefix}{item.pk}')
            item.edit_open = bound is not None
        return items

    cv_form = CVProfileForm(instance=cv)
    exp_form = CVExperienceForm()
    edu_form = CVEducationForm()
    cert_form = CVCertificationForm()

    context = {
        'student': student,
        'cv': cv,
        'cv_form': cv_form,
        'exp_form': exp_form,
        'edu_form': edu_form,
        'cert_form': cert_form,
        'experiences': with_edit_forms(cv.experiences.all(), CVExperienceForm, 'exp'),
        'educations': with_edit_forms(cv.educations.all(), CVEducationForm, 'edu'),
        'certifications': with_edit_forms(cv.certifications.all(), CVCertificationForm, 'cert'),
        'active_tab': active_tab,
    }
    return render(request, 'accounts/cv_builder.html', context)


@login_required
def cv_preview_view(request):
    """Xem trước CV đã tạo"""
    if request.user.role != 'student':
        return redirect('home')
    student = get_object_or_404(Student, user=request.user)
    cv = get_object_or_404(CVProfile, student=student)
    context = {
        'student': student,
        'cv': cv,
        'experiences': cv.experiences.all(),
        'educations': cv.educations.all(),
        'certifications': cv.certifications.all(),
    }
    return render(request, 'accounts/cv_preview.html', context)


def _cv_avatar_data_uri(student, size=400):
    """Ảnh đại diện cắt vuông, nhúng trực tiếp vào PDF (xhtml2pdf không tự đọc được đường dẫn /media/)."""
    if not student.avatar:
        return None
    try:
        import base64
        from io import BytesIO
        from PIL import Image
        with student.avatar.open('rb') as fh:
            img = Image.open(fh)
            img = img.convert('RGB')
        w, h = img.size
        side = min(w, h)
        img = img.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2)).resize((size, size))
        buf = BytesIO()
        img.save(buf, 'JPEG', quality=88)
        return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode('ascii')
    except Exception:
        return None


@login_required
def cv_export_pdf_view(request):
    """Xuất CV ra file PDF"""
    if request.user.role != 'student':
        return redirect('home')
    student = get_object_or_404(Student, user=request.user)
    cv = get_object_or_404(CVProfile, student=student)

    context = {
        'student': student,
        'cv': cv,
        'experiences': cv.experiences.all(),
        'educations': cv.educations.all(),
        'certifications': cv.certifications.all(),
    }

    try:
        from xhtml2pdf import pisa
        from io import BytesIO

        template = get_template('accounts/cv_preview.html')
        fonts_dir = Path(settings.BASE_DIR) / 'static' / 'fonts'
        html = template.render({
            **context,
            'is_pdf': True,
            'avatar_src': _cv_avatar_data_uri(student),
            'pdf_font_regular': str(fonts_dir / 'DejaVuSans.ttf'),
            'pdf_font_bold': str(fonts_dir / 'DejaVuSans-Bold.ttf'),
        })
        result = BytesIO()
        try:
            pdf = pisa.pisaDocument(BytesIO(html.encode('UTF-8')), result)
        except Exception:
            # Một số phiên bản xhtml2pdf/reportlab lỗi khi dựng bố cục: báo lỗi nhẹ nhàng thay vì trang 500.
            logger.exception('Không thể tạo PDF cho CV của sinh viên %s', student.pk)
            messages.error(request, 'Có lỗi khi tạo PDF. Bạn có thể dùng nút In và chọn "Lưu dạng PDF".')
            return redirect('cv_preview')

        if not pdf.err:
            safe_name = slugify(student.full_name, allow_unicode=True) or f'sinh-vien-{student.pk}'
            filename = f"CV_{safe_name}.pdf"
            response = HttpResponse(result.getvalue(), content_type='application/pdf')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response
        else:
            messages.error(request, 'Có lỗi khi tạo PDF. Vui lòng thử lại.')
    except ImportError:
        messages.error(request, 'Thư viện xuất PDF chưa được cài đặt. Vui lòng liên hệ admin.')

    return redirect('cv_preview')
