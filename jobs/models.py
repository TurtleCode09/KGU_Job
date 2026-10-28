from django.db import models
from accounts.models import Employer, Skill, User


class Job(models.Model):
    JOB_TYPE_CHOICES = [
        ('fulltime', 'Toàn thời gian'),
        ('parttime', 'Bán thời gian'),
        ('internship', 'Thực tập'),
        ('remote', 'Làm từ xa'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Chờ duyệt'),
        ('active', 'Đang tuyển'),
        ('paused', 'Tạm dừng'),
        ('closed', 'Đã đóng'),
        ('rejected', 'Từ chối'),
    ]

    employer = models.ForeignKey(Employer, on_delete=models.CASCADE, related_name='jobs')
    title = models.CharField(max_length=300)
    description = models.TextField()
    requirements = models.TextField(blank=True)
    benefits = models.TextField(blank=True)
    location = models.CharField(max_length=200)
    job_type = models.CharField(max_length=20, choices=JOB_TYPE_CHOICES, default='fulltime')
    salary_min = models.IntegerField(null=True, blank=True)
    salary_max = models.IntegerField(null=True, blank=True)
    slots = models.IntegerField(default=1)
    skills_required = models.TextField(blank=True, help_text='Kỹ năng yêu cầu, phân cách bằng dấu phẩy')
    skill_tags = models.ManyToManyField(Skill, blank=True, related_name='jobs')
    deadline = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    rejection_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_jobs')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(salary_min__isnull=True) | models.Q(salary_min__gte=0),
                name='job_salary_min_non_negative',
            ),
            models.CheckConstraint(
                condition=models.Q(salary_max__isnull=True) | models.Q(salary_max__gte=0),
                name='job_salary_max_non_negative',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(salary_min__isnull=True)
                    | models.Q(salary_max__isnull=True)
                    | models.Q(salary_min__lte=models.F('salary_max'))
                ),
                name='job_salary_range_valid',
            ),
            models.CheckConstraint(
                condition=models.Q(slots__gte=1),
                name='job_slots_gte_1',
            ),
        ]

    def __str__(self):
        return f"{self.title} - {self.employer.company_name}"

    def get_skills_list(self):
        if self.pk:
            tag_names = list(self.skill_tags.values_list('name', flat=True))
            if tag_names:
                return tag_names
        return [s.strip() for s in self.skills_required.split(',') if s.strip()]

    def get_applications_taken(self):
        """Số lượt ứng tuyển đang chiếm chỗ (đơn bị từ chối thì nhả chỗ ra)."""
        return sum(1 for a in self.applications.all() if a.status != 'rejected')

    def get_slots_remaining(self):
        return max(self.slots - self.get_applications_taken(), 0)

    def is_full(self):
        return self.get_slots_remaining() <= 0

    def get_salary_display(self):
        if self.salary_min and self.salary_max:
            return f"{self.salary_min//1000000} - {self.salary_max//1000000}M"
        elif self.salary_min:
            return f"Từ {self.salary_min//1000000}M"
        return "Thỏa thuận"
