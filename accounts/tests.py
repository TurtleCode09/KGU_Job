from django.test import TestCase
from django.urls import reverse

from jobs.models import Job

from .models import CVProfile, Employer, Student, User


class RegistrationSecurityTests(TestCase):
    def test_public_registration_cannot_create_admin(self):
        response = self.client.post(reverse('register'), {
            'email': 'self-admin@example.com',
            'role': 'admin',
            'full_name': 'Self Admin',
            'phone': '0123456789',
            'password1': 'SecurePass938!',
            'password2': 'SecurePass938!',
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email='self-admin@example.com').exists())
        self.assertIn('role', response.context['form'].errors)

    def test_external_next_url_is_not_used_after_login(self):
        User.objects.create_user(
            email='student@example.com',
            password='SecurePass938!',
            role='student',
        )

        response = self.client.post(
            reverse('login') + '?next=https://example.org/phishing',
            {
                'username': 'student@example.com',
                'password': 'SecurePass938!',
            },
        )

        self.assertRedirects(response, reverse('home'))

    def test_employer_registration_requires_company_name(self):
        response = self.client.post(reverse('register'), {
            'email': 'employer@example.com',
            'role': 'employer',
            'full_name': 'Nguyễn Tuyển Dụng',
            'phone': '0123456789',
            'company_name': '',
            'password1': 'SecurePass938!',
            'password2': 'SecurePass938!',
        })

        self.assertEqual(response.status_code, 200)
        self.assertIn('company_name', response.context['form'].errors)
        self.assertFalse(User.objects.filter(email='employer@example.com').exists())

    def test_logout_only_accepts_post(self):
        user = User.objects.create_user(
            email='student@example.com',
            password='SecurePass938!',
            role='student',
        )
        self.client.force_login(user)

        self.assertEqual(self.client.get(reverse('logout')).status_code, 405)
        response = self.client.post(reverse('logout'))

        self.assertRedirects(response, reverse('login'))
        self.assertNotIn('_auth_user_id', self.client.session)


class AdminPanelSecurityTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            email='admin@example.com',
            password='SecurePass938!',
        )
        self.client.force_login(self.admin)

    def test_admin_cannot_ban_current_account(self):
        response = self.client.post(reverse('toggle_ban_user', args=[self.admin.pk]))

        self.admin.refresh_from_db()
        self.assertRedirects(response, reverse('admin_users'))
        self.assertTrue(self.admin.is_active)
        self.assertFalse(self.admin.is_banned)

    def test_statistics_handles_invalid_days(self):
        response = self.client.get(reverse('admin_statistics'), {'days': 'invalid'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['days'], 30)

    def test_employer_verification_is_synchronized_to_user(self):
        user = User.objects.create_user(
            email='employer@example.com',
            password='SecurePass938!',
            role='employer',
        )
        employer = Employer.objects.create(
            user=user,
            company_name='KGU Tech',
        )

        self.client.post(reverse('toggle_verify_employer', args=[employer.pk]))

        employer.refresh_from_db()
        user.refresh_from_db()
        self.assertTrue(employer.is_verified)
        self.assertTrue(user.is_verified)


class CvPdfExportTests(TestCase):
    def test_student_can_export_online_cv_as_pdf(self):
        user = User.objects.create_user(
            email='student@example.com',
            password='SecurePass938!',
            role='student',
        )
        student = Student.objects.create(
            user=user,
            full_name='Nguyễn Văn An',
            major='Công nghệ thông tin',
        )
        CVProfile.objects.create(
            student=student,
            objective='Trở thành lập trình viên backend.',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('cv_export_pdf'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF'))


class AdminProfileTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email='admin@example.com', password='OldPass#2024xyz', role='admin'
        )

    def test_admin_profile_page_opens(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('profile'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Hồ sơ Admin')

    def test_admin_can_change_password_and_stay_logged_in(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('profile'), {
            'old_password': 'OldPass#2024xyz',
            'new_password1': 'NewPass#2025abc',
            'new_password2': 'NewPass#2025abc',
        })
        self.assertRedirects(response, reverse('profile'))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password('NewPass#2025abc'))
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)


class RegisterPageTests(TestCase):
    def test_register_page_renders(self):
        response = self.client.get(reverse('register'))
        self.assertEqual(response.status_code, 200)


class BreadcrumbTests(TestCase):
    def setUp(self):
        employer_user = User.objects.create_user(email='e@example.com', password='SecurePass938!', role='employer')
        self.employer = Employer.objects.create(user=employer_user, company_name='Grab VN', is_verified=True)
        self.job = Job.objects.create(
            employer=self.employer, title='Android Developer', description='Mô tả',
            location='Hà Nội', status='active',
        )
        self.student_user = User.objects.create_user(email='s@example.com', password='SecurePass938!', role='student')
        Student.objects.create(user=self.student_user, full_name='Nguyễn An')
        self.admin = User.objects.create_user(email='a@example.com', password='SecurePass938!', role='admin')

    def test_home_has_no_breadcrumb(self):
        self.assertNotContains(self.client.get(reverse('home')), 'aria-label="Đường dẫn"')

    def test_job_detail_trail(self):
        page = self.client.get(reverse('job_detail', args=[self.job.pk]))
        self.assertContains(page, 'aria-label="Đường dẫn"')
        self.assertContains(page, 'Trang chủ')
        self.assertContains(page, 'Việc làm')
        self.assertContains(page, 'Android Developer')

    def test_employer_applications_trail_links_back_to_manage_jobs(self):
        self.client.force_login(self.employer.user)
        page = self.client.get(reverse('job_applications', args=[self.job.pk]))
        self.assertContains(page, 'href="%s"' % reverse('manage_jobs'))
        self.assertContains(page, 'Đơn ứng tuyển')

    def test_admin_student_detail_trail(self):
        self.client.force_login(self.admin)
        student = Student.objects.get(user=self.student_user)
        page = self.client.get(reverse('admin_student_detail', args=[student.pk]))
        self.assertContains(page, 'href="%s"' % reverse('admin_students'))
        self.assertContains(page, 'Nguyễn An')

    def test_other_user_cannot_see_conversation_label(self):
        from conversations.models import Conversation
        conv = Conversation.objects.create(
            student=Student.objects.get(user=self.student_user), employer=self.employer)
        other = User.objects.create_user(email='o@example.com', password='SecurePass938!', role='student')
        Student.objects.create(user=other, full_name='Người Lạ')
        self.client.force_login(other)
        self.client.get(reverse('conversation_detail', args=[conv.pk]))
        from django.test import RequestFactory
        from kgu_job.breadcrumbs import _build
        req = RequestFactory().get(reverse('conversation_detail', args=[conv.pk]))
        req.user = other
        from django.urls import resolve
        req.resolver_match = resolve(req.path)
        trail = _build(req)
        self.assertEqual(trail[-1][0], 'Cuộc trò chuyện')


class HeaderStyleTests(TestCase):
    def test_header_styles_are_inline_so_they_do_not_depend_on_static_files(self):
        page = self.client.get(reverse('login'))
        self.assertContains(page, '.kh-logo')
        self.assertContains(page, 'id="kgu-header"')
