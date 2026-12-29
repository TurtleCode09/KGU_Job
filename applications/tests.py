from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from accounts.models import CVProfile, Employer, Student, User
from jobs.models import Job

from .models import Application, ApplicationStatusHistory


class CvFixtureMixin:
    def setUp(self):
        self.student_user = User.objects.create_user(
            email='student@example.com',
            password='SecurePass938!',
            role='student',
        )
        self.student = Student.objects.create(
            user=self.student_user,
            full_name='Nguyễn Văn An',
        )
        self.cv = CVProfile.objects.create(
            student=self.student,
            objective='Trở thành lập trình viên backend.',
        )

        self.employer_user = User.objects.create_user(
            email='employer@example.com',
            password='SecurePass938!',
            role='employer',
        )
        self.employer = Employer.objects.create(
            user=self.employer_user,
            company_name='KGU Tech',
            is_verified=True,
        )
        self.job = Job.objects.create(
            employer=self.employer,
            title='Backend Developer',
            description='Phát triển hệ thống.',
            location='Kiên Giang',
            status='active',
        )

    def tearDown(self):
        for application in Application.objects.exclude(cv_file=''):
            if application.cv_file:
                application.cv_file.delete(save=False)


class ApplicationCvTests(CvFixtureMixin, TestCase):
    def test_online_cv_is_recorded_and_visible_to_job_employer(self):
        self.client.force_login(self.student_user)
        response = self.client.post(reverse('apply_job', args=[self.job.pk]), {
            'cover_letter': 'Tôi phù hợp với vị trí này.',
            'cv_type': 'online',
        })

        application = Application.objects.get(student=self.student, job=self.job)
        self.assertRedirects(response, reverse('my_applications'))
        self.assertEqual(application.cv_source, 'online')
        self.assertEqual(application.note, '')

        self.client.force_login(self.employer_user)
        cv_response = self.client.get(
            reverse('application_online_cv', args=[application.pk])
        )
        self.assertEqual(cv_response.status_code, 200)
        self.assertContains(cv_response, 'Trở thành lập trình viên backend.')

    def test_other_employer_cannot_view_online_cv(self):
        application = Application.objects.create(
            student=self.student,
            job=self.job,
            cv_source='online',
        )
        other_user = User.objects.create_user(
            email='other@example.com',
            password='SecurePass938!',
            role='employer',
        )
        Employer.objects.create(
            user=other_user,
            company_name='Other Company',
            is_verified=True,
        )
        self.client.force_login(other_user)

        response = self.client.get(
            reverse('application_online_cv', args=[application.pk])
        )

        self.assertEqual(response.status_code, 404)

    def test_upload_option_requires_a_file(self):
        self.client.force_login(self.student_user)

        response = self.client.post(reverse('apply_job', args=[self.job.pk]), {
            'cover_letter': 'Ứng tuyển không có file.',
            'cv_type': 'upload',
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Application.objects.exists())
        self.assertContains(response, 'Vui lòng chọn file CV')

    def test_uploaded_cv_is_accepted(self):
        self.client.force_login(self.student_user)
        cv_file = SimpleUploadedFile(
            'cv.pdf',
            b'%PDF-1.4 test content',
            content_type='application/pdf',
        )

        response = self.client.post(reverse('apply_job', args=[self.job.pk]), {
            'cover_letter': 'CV đính kèm.',
            'cv_type': 'upload',
            'cv_file': cv_file,
        })

        application = Application.objects.get()
        self.assertRedirects(response, reverse('my_applications'))
        self.assertEqual(application.cv_source, 'upload')
        self.assertTrue(application.cv_file.name.endswith('.pdf'))


class ApplicationActionSecurityTests(TestCase):
    def setUp(self):
        student_user = User.objects.create_user(
            email='student@example.com',
            password='SecurePass938!',
            role='student',
        )
        self.student = Student.objects.create(user=student_user, full_name='Student')
        employer_user = User.objects.create_user(
            email='employer@example.com',
            password='SecurePass938!',
            role='employer',
        )
        employer = Employer.objects.create(
            user=employer_user,
            company_name='KGU Tech',
            is_verified=True,
        )
        self.job = Job.objects.create(
            employer=employer,
            title='Backend Developer',
            description='Phát triển hệ thống.',
            location='Kiên Giang',
            status='active',
        )
        self.application = Application.objects.create(
            student=self.student,
            job=self.job,
        )
        self.employer_user = employer_user

    def test_status_update_only_accepts_post(self):
        self.client.force_login(self.employer_user)

        response = self.client.get(
            reverse('update_application_status', args=[self.application.pk])
        )

        self.assertEqual(response.status_code, 405)

    def test_unchanged_status_and_note_do_not_create_history(self):
        self.client.force_login(self.employer_user)

        self.client.post(
            reverse('update_application_status', args=[self.application.pk]),
            {'status': 'pending', 'note': ''},
        )

        self.assertFalse(ApplicationStatusHistory.objects.exists())

    def test_save_job_only_accepts_post(self):
        self.client.force_login(self.student.user)

        response = self.client.get(reverse('toggle_save_job', args=[self.job.pk]))

        self.assertEqual(response.status_code, 405)


class JobSlotsRemainingTests(TestCase):
    """Vị trí chỉ bị trừ khi doanh nghiệp chuyển đơn sang "Đã chấp nhận"."""

    def setUp(self):
        self.employer_user = User.objects.create_user(
            email='boss@example.com', password='SecurePass938!', role='employer'
        )
        employer = Employer.objects.create(
            user=self.employer_user, company_name='KGU Tech', is_verified=True
        )
        self.job = Job.objects.create(
            employer=employer,
            title='Backend Developer',
            description='Phát triển hệ thống.',
            location='Hà Nội',
            slots=2,
            status='active',
        )
        self.students = []
        for i in range(3):
            user = User.objects.create_user(
                email=f's{i}@example.com', password='SecurePass938!', role='student'
            )
            student = Student.objects.create(user=user, full_name=f'SV {i}')
            CVProfile.objects.create(student=student, objective='Mục tiêu')
            self.students.append((user, student))

    def _apply(self, user):
        self.client.force_login(user)
        return self.client.post(
            reverse('apply_job', args=[self.job.pk]),
            {'cv_type': 'online', 'cover_letter': 'Xin chào'},
        )

    def _set_status(self, student, status):
        application = Application.objects.get(student=student, job=self.job)
        self.client.force_login(self.employer_user)
        return self.client.post(
            reverse('update_application_status', args=[application.pk]),
            {'status': status, 'note': ''},
        )

    def _remaining(self):
        return Job.objects.get(pk=self.job.pk).get_slots_remaining()

    def test_applying_does_not_use_a_slot(self):
        self.assertEqual(self._remaining(), 2)
        self._apply(self.students[0][0])
        self._apply(self.students[1][0])
        self._apply(self.students[2][0])
        self.assertEqual(Application.objects.filter(job=self.job).count(), 3)
        self.assertEqual(self._remaining(), 2)

    def test_slot_is_used_only_when_employer_accepts(self):
        for user, _ in self.students[:2]:
            self._apply(user)
        self._set_status(self.students[0][1], 'reviewing')
        self._set_status(self.students[0][1], 'interview')
        self.assertEqual(self._remaining(), 2)
        self._set_status(self.students[0][1], 'accepted')
        self.assertEqual(self._remaining(), 1)
        self._set_status(self.students[1][1], 'accepted')
        self.assertEqual(self._remaining(), 0)

    def test_slot_returns_when_accepted_application_is_changed(self):
        self._apply(self.students[0][0])
        self._set_status(self.students[0][1], 'accepted')
        self.assertEqual(self._remaining(), 1)
        self._set_status(self.students[0][1], 'rejected')
        self.assertEqual(self._remaining(), 2)

    def test_cannot_accept_more_than_slots(self):
        for user, _ in self.students:
            self._apply(user)
        self._set_status(self.students[0][1], 'accepted')
        self._set_status(self.students[1][1], 'accepted')
        self._set_status(self.students[2][1], 'accepted')
        third = Application.objects.get(student=self.students[2][1], job=self.job)
        self.assertEqual(third.status, 'pending')
        self.assertEqual(Application.objects.filter(job=self.job, status='accepted').count(), 2)

    def test_editing_note_of_accepted_application_is_still_allowed_when_full(self):
        self._apply(self.students[0][0])
        self._apply(self.students[1][0])
        self._set_status(self.students[0][1], 'accepted')
        self._set_status(self.students[1][1], 'accepted')
        application = Application.objects.get(student=self.students[0][1], job=self.job)
        self.client.force_login(self.employer_user)
        self.client.post(reverse('update_application_status', args=[application.pk]),
                         {'status': 'accepted', 'note': 'Hẹn nhận việc thứ Hai'})
        application.refresh_from_db()
        self.assertEqual(application.status, 'accepted')
        self.assertEqual(application.note, 'Hẹn nhận việc thứ Hai')

    def test_cannot_apply_once_all_slots_are_accepted(self):
        self._apply(self.students[0][0])
        self._apply(self.students[1][0])
        self._set_status(self.students[0][1], 'accepted')
        self._set_status(self.students[1][1], 'accepted')
        response = self._apply(self.students[2][0])
        self.assertRedirects(response, reverse('job_detail', args=[self.job.pk]))
        self.assertEqual(Application.objects.filter(job=self.job).count(), 2)

    def test_pages_show_remaining_and_full_state(self):
        self._apply(self.students[0][0])
        self._set_status(self.students[0][1], 'accepted')
        page = self.client.get(reverse('job_detail', args=[self.job.pk]))
        self.assertContains(page, 'Còn 1/2 vị trí')
        self._apply(self.students[1][0])
        self._set_status(self.students[1][1], 'accepted')
        self.client.force_login(self.students[2][0])
        page = self.client.get(reverse('job_detail', args=[self.job.pk]))
        self.assertContains(page, 'Đã tuyển đủ')
        self.assertNotContains(page, reverse('apply_job', args=[self.job.pk]))
        self.client.force_login(self.employer_user)
        page = self.client.get(reverse('job_applications', args=[self.job.pk]))
        self.assertContains(page, '2/2')


class JobDetailRedesignTests(TestCase):
    def setUp(self):
        from datetime import timedelta
        from django.utils import timezone
        employer_user = User.objects.create_user(email='hr@example.com', password='SecurePass938!', role='employer')
        employer = Employer.objects.create(user=employer_user, company_name='Công ty ABC', is_verified=True)
        self.job = Job.objects.create(
            employer=employer, title='Android Developer', description='Phát triển ứng dụng.',
            requirements='- Kinh nghiệm Android 2+ năm\n- Kotlin/Java\n\n• Real-time',
            benefits='1. Lương 15-28M\n2. Relocation package',
            location='Hà Nội', slots=3, status='active',
            deadline=timezone.localdate() + timedelta(days=3),
        )

    def test_lists_and_deadline_helpers(self):
        self.assertEqual(self.job.get_requirements_list(), ['Kinh nghiệm Android 2+ năm', 'Kotlin/Java', 'Real-time'])
        self.assertEqual(self.job.get_benefits_list(), ['Lương 15-28M', 'Relocation package'])
        self.assertEqual(self.job.get_deadline_days_left(), 3)
        self.assertEqual(self.job.get_slots_remaining_percent(), 100)

    def test_page_shows_highlights(self):
        page = self.client.get(reverse('job_detail', args=[self.job.pk]))
        self.assertContains(page, 'Mức lương')
        self.assertContains(page, 'Còn 3/3 vị trí')
        self.assertContains(page, 'Chỉ còn 3 ngày')
        self.assertContains(page, 'Kinh nghiệm Android 2+ năm')
        self.assertContains(page, 'Relocation package')


class ApplyDeadlineTests(CvFixtureMixin, TestCase):
    def test_cannot_apply_after_deadline(self):
        from datetime import timedelta
        from django.utils import timezone
        Job.objects.filter(pk=self.job.pk).update(deadline=timezone.localdate() - timedelta(days=1))
        self.client.force_login(self.student_user)
        resp = self.client.post(reverse('apply_job', args=[self.job.pk]), {'cv_type': 'online', 'cover_letter': 'x'})
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Application.objects.filter(student=self.student, job=self.job).exists())

    def test_can_apply_on_deadline_day(self):
        from django.utils import timezone
        Job.objects.filter(pk=self.job.pk).update(deadline=timezone.localdate())
        self.client.force_login(self.student_user)
        self.client.post(reverse('apply_job', args=[self.job.pk]), {'cv_type': 'online', 'cover_letter': 'x'})
        self.assertTrue(Application.objects.filter(student=self.student, job=self.job).exists())


class StudentListPagesTests(CvFixtureMixin, TestCase):
    def test_my_applications_shows_progress_and_filters(self):
        self.client.force_login(self.student_user)
        Application.objects.create(student=self.student, job=self.job, cv_source='online', status='interview')
        resp = self.client.get(reverse('my_applications'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['counts']['interview'], 1)
        filtered = self.client.get(reverse('my_applications') + '?status=accepted')
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(len(filtered.context['applications']), 0)

    def test_saved_jobs_marks_expired_and_applied(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import SavedJob
        Job.objects.filter(pk=self.job.pk).update(deadline=timezone.localdate() - timedelta(days=1))
        SavedJob.objects.create(student=self.student, job=self.job)
        self.client.force_login(self.student_user)
        resp = self.client.get(reverse('saved_jobs'))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context['saved_jobs'][0].expired)
