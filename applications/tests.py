from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from accounts.models import CVProfile, Employer, Student, User
from jobs.models import Job

from .models import Application, ApplicationStatusHistory


class ApplicationCvTests(TestCase):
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
    def setUp(self):
        employer_user = User.objects.create_user(
            email='boss@example.com', password='SecurePass938!', role='employer'
        )
        employer = Employer.objects.create(
            user=employer_user, company_name='KGU Tech', is_verified=True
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

    def test_remaining_slots_decrease_after_each_application(self):
        self.assertEqual(self.job.get_slots_remaining(), 2)
        self._apply(self.students[0][0])
        self.assertEqual(Job.objects.get(pk=self.job.pk).get_slots_remaining(), 1)
        self._apply(self.students[1][0])
        self.assertEqual(Job.objects.get(pk=self.job.pk).get_slots_remaining(), 0)

    def test_cannot_apply_when_full(self):
        self._apply(self.students[0][0])
        self._apply(self.students[1][0])
        response = self._apply(self.students[2][0])
        self.assertRedirects(response, reverse('job_detail', args=[self.job.pk]))
        self.assertEqual(Application.objects.filter(job=self.job).count(), 2)

    def test_rejected_application_frees_a_slot(self):
        self._apply(self.students[0][0])
        self._apply(self.students[1][0])
        Application.objects.filter(student=self.students[0][1]).update(status='rejected')
        self.assertEqual(Job.objects.get(pk=self.job.pk).get_slots_remaining(), 1)

    def test_detail_page_shows_remaining_and_full_state(self):
        self._apply(self.students[0][0])
        page = self.client.get(reverse('job_detail', args=[self.job.pk]))
        self.assertContains(page, 'Còn 1/2 vị trí')
        self._apply(self.students[1][0])
        self.client.force_login(self.students[2][0])
        page = self.client.get(reverse('job_detail', args=[self.job.pk]))
        self.assertContains(page, 'Đã đủ số lượng')
        self.assertNotContains(page, reverse('apply_job', args=[self.job.pk]))
