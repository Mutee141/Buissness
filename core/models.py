from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from rest_framework.authtoken.models import Token
import uuid
from django.conf import settings



class User(AbstractUser):
    ROLE_CHOICES = [
        ('cto', 'CTO (Executive)'),
        ('project_manager', 'Project Manager'),
        ('team_lead', 'Team Lead'),
        ('employee', 'Employee'),
        # Legacy aliases kept for backward compatibility
        ('admin', 'Admin'),
        ('manager', 'Manager'),
    ]

    email = models.EmailField(unique=True)
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    job_title = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    bio = models.TextField(blank=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='employee')
    reports_to = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='direct_reports',
        help_text='Direct supervisor in the organizational hierarchy (PM for Team Lead, Team Lead for Employee).'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    has_completed_onboarding = models.BooleanField(default=False)
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']

    class Meta:
        db_table = 'accounts_user'

    def __str__(self):
        return self.email

    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip() or self.email

    def is_cto(self):
        return self.role in ['cto', 'admin'] or self.is_superuser

    def is_project_manager(self):
        return self.role in ['project_manager', 'manager']

    def is_team_lead(self):
        return self.role == 'team_lead'

    def is_employee(self):
        return self.role == 'employee'

    def is_admin_role(self):
        return self.is_cto()

    def is_manager_role(self):
        return self.is_cto() or self.is_project_manager()

    def is_lead_or_above(self):
        return self.is_cto() or self.is_project_manager() or self.is_team_lead()

    def can_manage_billing(self):
        return self.is_cto()

    def can_manage_employees(self):
        return self.is_cto() or self.is_project_manager()

    def can_manage_hierarchy(self):
        return self.is_cto()

    def can_delete_anything(self):
        return self.is_cto()

    def get_role_tier(self):
        if self.is_cto():
            return 1
        if self.is_project_manager():
            return 2
        if self.is_team_lead():
            return 3
        return 4

    def get_subordinates(self):
        """Return all users under this user in the organizational hierarchy."""
        if self.is_cto():
            return User.objects.exclude(pk=self.pk)
        if self.is_project_manager():
            direct_ids = list(self.direct_reports.values_list('id', flat=True))
            indirect_ids = list(
                User.objects.filter(reports_to_id__in=direct_ids).values_list('id', flat=True)
            )
            return User.objects.filter(id__in=set(direct_ids + indirect_ids))
        if self.is_team_lead():
            return self.direct_reports.all()
        return User.objects.none()

    def get_visible_projects(self):
        """Return projects visible to this user based on their hierarchy role."""
        from django.db.models import Q
        if self.is_cto():
            return Project.objects.all()
        sub_ids = list(self.get_subordinates().values_list('id', flat=True))
        if self.is_project_manager():
            return Project.objects.filter(
                Q(owner=self) | Q(members=self) | Q(owner_id__in=sub_ids)
            ).distinct()
        return Project.objects.filter(
            Q(owner=self) | Q(members=self) | Q(tasks__assigned_to=self)
        ).distinct()

    def get_visible_tasks(self):
        """Return tasks visible to this user based on their hierarchy role."""
        from django.db.models import Q
        if self.is_cto():
            return Task.objects.all()
        sub_ids = list(self.get_subordinates().values_list('id', flat=True))
        if self.is_project_manager():
            visible_proj_ids = self.get_visible_projects().values_list('id', flat=True)
            return Task.objects.filter(
                Q(project_id__in=visible_proj_ids) |
                Q(assigned_to=self) |
                Q(assigned_to_id__in=sub_ids) |
                Q(created_by=self)
            ).distinct()
        if self.is_team_lead():
            return Task.objects.filter(
                Q(assigned_to=self) |
                Q(assigned_to_id__in=sub_ids) |
                Q(created_by=self)
            ).distinct()
        return Task.objects.filter(Q(assigned_to=self) | Q(created_by=self)).distinct()



@receiver(post_save, sender=User)
def create_auth_token(sender, instance, created, **kwargs):
    if created:
        Token.objects.create(user=instance)


#--------------------------------------PROJECTS/TASK---------------------------->   


class Project(models.Model):
    STATUS_CHOICES = [
        ('planning',    'Planning'),
        ('active',      'Active'),
        ('on_hold',     'On Hold'),
        ('completed',   'Completed'),
        ('cancelled',   'Cancelled'),
    ]
    PRIORITY_CHOICES = [
        ('low',      'Low'),
        ('medium',   'Medium'),
        ('high',     'High'),
        ('critical', 'Critical'),
    ]

    name        = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status      = models.CharField(max_length=20, choices=STATUS_CHOICES, default='planning')
    priority    = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='medium')
    owner       = models.ForeignKey(User, on_delete=models.CASCADE, related_name='owned_projects')
    members     = models.ManyToManyField(User, related_name='projects', blank=True)
    start_date  = models.DateField(blank=True, null=True)
    end_date    = models.DateField(blank=True, null=True)
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['-created_at']


class Task(models.Model):
    STATUS_CHOICES = [
        ('todo',        'To Do'),
        ('in_progress', 'In Progress'),
        ('review',      'In Review'),
        ('done',        'Done'),
    ]
    PRIORITY_CHOICES = [
        ('low',      'Low'),
        ('medium',   'Medium'),
        ('high',     'High'),
        ('critical', 'Critical'),
    ]

    title       = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    status      = models.CharField(max_length=20, choices=STATUS_CHOICES, default='todo')
    priority    = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='medium')
    project     = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='tasks', null=True, blank=True)
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_tasks')
    created_by  = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_tasks')
    due_date    = models.DateField(blank=True, null=True)
    created_at  = models.DateTimeField(auto_now_add=True)
    updated_at  = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title

    class Meta:
        ordering = ['-created_at']

class Comment(models.Model):
    task       = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='comments')
    author     = models.ForeignKey(User, on_delete=models.CASCADE, related_name='comments')
    content    = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"{self.author.email} on {self.task.title}"




#----------------------------EMPLOYEES------------------------------------->    

# Employee models use the existing User model defined above; no need for duplicate imports.


class Department(models.Model):
    name        = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    created_at  = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    class Meta:
        db_table = 'employees_department'


class Employee(models.Model):
    STATUS_CHOICES = [
        ('active',     'Active'),
        ('inactive',   'Inactive'),
        ('on_leave',   'On Leave'),
        ('terminated', 'Terminated'),
    ]

    user            = models.OneToOneField(User, on_delete=models.CASCADE, related_name='employee_profile')
    department      = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name='employees')
    employee_id     = models.CharField(max_length=20, unique=True)
    status          = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    date_of_joining = models.DateField(blank=True, null=True)
    salary          = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    created_at      = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.get_full_name()} ({self.employee_id})"

    class Meta:
        db_table = 'employees_employee'




# ------------------------------MEETINGS--------------------------------->  


class Meeting(models.Model):
    STATUS_CHOICES = [
        ('scheduled',  'Scheduled'),
        ('completed',  'Completed'),
        ('cancelled',  'Cancelled'),
    ]

    title        = models.CharField(max_length=200)
    description  = models.TextField(blank=True)
    status       = models.CharField(max_length=20, choices=STATUS_CHOICES, default='scheduled')
    organizer    = models.ForeignKey(User, on_delete=models.CASCADE, related_name='organized_meetings')
    attendees    = models.ManyToManyField(User, related_name='meetings', blank=True)
    start_time   = models.DateTimeField()
    end_time     = models.DateTimeField()
    location     = models.CharField(max_length=200, blank=True)
    meeting_link = models.URLField(blank=True)
    notes        = models.TextField(blank=True)
    ai_summary   = models.TextField(blank=True)   # AI will fill this
    created_at   = models.DateTimeField(auto_now_add=True)

    # Google Calendar integration fields
    google_event_id   = models.CharField(max_length=255, blank=True, null=True)
    calendar_provider = models.CharField(max_length=50, default='google', blank=True)
    google_meet_link  = models.URLField(max_length=1024, blank=True, null=True)
    last_synced       = models.DateTimeField(blank=True, null=True)
    sync_status       = models.CharField(max_length=50, default='pending', blank=True)

    def __str__(self):
        return self.title

    class Meta:
        db_table = 'meetings_meeting'
        ordering = ['-start_time']


class GoogleCalendarToken(models.Model):
    user          = models.OneToOneField(User, on_delete=models.CASCADE, related_name='google_calendar_token')
    access_token  = models.TextField()
    refresh_token = models.TextField(null=True, blank=True)
    token_uri     = models.CharField(max_length=255, default='https://oauth2.googleapis.com/token')
    client_id     = models.CharField(max_length=255)
    client_secret = models.CharField(max_length=255)
    scopes        = models.TextField()
    expires_at    = models.DateTimeField()
    created_at    = models.DateTimeField(auto_now_add=True)
    updated_at    = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Google Calendar Token for {self.user.email}"

    class Meta:
        db_table = 'google_calendar_tokens'



#---------------------DOCUMENTS------------------------------>

class Document(models.Model):
    CATEGORY_CHOICES = [
        ('general',   'General'),
        ('hr',        'HR'),
        ('finance',   'Finance'),
        ('legal',     'Legal'),
        ('technical', 'Technical'),
        ('policy',    'Policy'),
    ]

    title       = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    file        = models.FileField(upload_to='documents/%Y/%m/')
    category    = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='general')
    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='documents')
    ai_summary  = models.TextField(blank=True)   # AI will fill this
    created_at  = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

    def get_file_extension(self):
        """Return the uppercase file extension (e.g. 'PDF', 'DOCX')."""
        import os
        if self.file:
            _, ext = os.path.splitext(self.file.name)
            return ext.lstrip('.').upper()
        return ''

    def get_file_size(self):
        """Return a human-readable file size string (e.g. '1.2 MB')."""
        try:
            size = self.file.size
            if size < 1024:
                return f'{size} B'
            elif size < 1024 ** 2:
                return f'{size / 1024:.1f} KB'
            else:
                return f'{size / 1024 ** 2:.1f} MB'
        except Exception:
            return ''

    class Meta:
        ordering = ['-created_at']


#---------------------BILLING------------------------------>



class Subscription(models.Model):
    PLAN_CHOICES = [
        ('free',       'Free'),
        ('pro',        'Pro'),
        ('enterprise', 'Enterprise'),
    ]
    STATUS_CHOICES = [
        ('active',    'Active'),
        ('cancelled', 'Cancelled'),
        ('past_due',  'Past Due'),
        ('trialing',  'Trialing'),
    ]

    user                    = models.OneToOneField(User, on_delete=models.CASCADE, related_name='subscription')
    plan                    = models.CharField(max_length=20, choices=PLAN_CHOICES, default='free')
    status                  = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    stripe_customer_id      = models.CharField(max_length=100, blank=True)
    stripe_subscription_id  = models.CharField(max_length=100, blank=True)
    current_period_end      = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end    = models.BooleanField(default=False)
    created_at              = models.DateTimeField(auto_now_add=True)
    updated_at              = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.email} — {self.plan}"

    def is_pro(self):
        return self.plan in ['pro', 'enterprise'] and self.status == 'active'

    def is_enterprise(self):
        return self.plan == 'enterprise' and self.status == 'active'

    def get_plan_limits(self):
        limits = {
            'free': {
                'users':    3,
                'projects': 5,
                'ai_calls': 10,
                'storage':  '1 GB',
            },
            'pro': {
                'users':    25,
                'projects': 999,
                'ai_calls': 500,
                'storage':  '50 GB',
            },
            'enterprise': {
                'users':    999,
                'projects': 999,
                'ai_calls': 9999,
                'storage':  'Unlimited',
            },
        }
        return limits.get(self.plan, limits['free'])


class PaymentHistory(models.Model):
    user            = models.ForeignKey(User, on_delete=models.CASCADE, related_name='payments')
    stripe_invoice_id = models.CharField(max_length=100, blank=True)
    amount          = models.DecimalField(max_digits=10, decimal_places=2)
    currency        = models.CharField(max_length=10, default='usd')
    status          = models.CharField(max_length=30, default='paid')
    description     = models.CharField(max_length=200, blank=True)
    invoice_url     = models.URLField(blank=True)
    paid_at         = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-paid_at']

    def __str__(self):
        return f"{self.user.email} — ${self.amount}"


#-----------------------INVITES----------------



class Invite(models.Model):
    ROLE_CHOICES = [
        ('admin',    'Admin'),
        ('manager',  'Manager'),
        ('employee', 'Employee'),
    ]

    email      = models.EmailField()
    token      = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    role       = models.CharField(max_length=20, choices=ROLE_CHOICES, default='employee')
    invited_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_invites')
    is_used    = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Invite to {self.email}"

    def is_expired(self):
        from django.utils import timezone
        from datetime import timedelta
        return timezone.now() > self.created_at + timedelta(days=7)



# ------------------------------TIMETRACKING---------------------------->

class TimeEntry(models.Model):
    user        = models.ForeignKey(User, on_delete=models.CASCADE, related_name='core_user_time_entries')
    task        = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='core_task_time_entries', null=True, blank=True)
    project     = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True, blank=True, related_name='core_project_time_entries')
    description = models.CharField(max_length=300, blank=True)
    hours       = models.DecimalField(max_digits=5, decimal_places=2)
    date        = models.DateField()
    is_billable = models.BooleanField(default=True)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']

    def __str__(self):
        return f"{self.user.email} — {self.hours}h on {self.date}"




# ---------------------Notifications-------------------------------

class Notification(models.Model):
    TYPE_CHOICES = [
        ('task_assigned',   'Task Assigned'),
        ('task_due',        'Task Due Soon'),
        ('task_completed',  'Task Completed'),
        ('project_update',  'Project Update'),
        ('meeting_reminder','Meeting Reminder'),
        ('meeting_created', 'Meeting Created'),
        ('document_upload', 'Document Uploaded'),
        ('general',         'General'),
    ]

    recipient   = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    sender      = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='sent_notifications')
    notif_type  = models.CharField(max_length=30, choices=TYPE_CHOICES, default='general')
    title       = models.CharField(max_length=200)
    message     = models.TextField()
    link        = models.CharField(max_length=300, blank=True)
    is_read     = models.BooleanField(default=False)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.recipient.email} — {self.title}"

    def get_icon(self):
        icons = {
            'task_assigned':    'fa-list-check',
            'task_due':         'fa-clock',
            'task_completed':   'fa-circle-check',
            'project_update':   'fa-diagram-project',
            'meeting_reminder': 'fa-video',
            'meeting_created':  'fa-calendar-plus',
            'document_upload':  'fa-file-arrow-up',
            'general':          'fa-bell',
        }
        return icons.get(self.notif_type, 'fa-bell')

    def get_color(self):
        colors = {
            'task_assigned':    'indigo',
            'task_due':         'red',
            'task_completed':   'green',
            'project_update':   'violet',
            'meeting_reminder': 'amber',
            'meeting_created':  'blue',
            'document_upload':  'teal',
            'general':          'gray',
        }
        return colors.get(self.notif_type, 'gray')


class NotificationPreference(models.Model):
    user                    = models.OneToOneField(User, on_delete=models.CASCADE, related_name='notif_preferences')
    task_assigned           = models.BooleanField(default=True)
    task_due                = models.BooleanField(default=True)
    task_completed          = models.BooleanField(default=True)
    project_update          = models.BooleanField(default=True)
    meeting_reminder        = models.BooleanField(default=True)
    meeting_created         = models.BooleanField(default=True)
    document_upload         = models.BooleanField(default=False)
    email_task_assigned     = models.BooleanField(default=True)
    email_task_due          = models.BooleanField(default=True)
    email_meeting_reminder  = models.BooleanField(default=True)
    email_meeting_created   = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.user.email} preferences"


#---------------------Audit-------------------------------->



class AuditLog(models.Model):
    ACTION_CHOICES = [
        ('create', 'Created'),
        ('update', 'Updated'),
        ('delete', 'Deleted'),
        ('login',  'Logged in'),
        ('logout', 'Logged out'),
    ]

    user         = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name='audit_logs',
    )
    action       = models.CharField(max_length=20, choices=ACTION_CHOICES, default='create')
    model_name   = models.CharField(max_length=50, default='')
    object_repr  = models.CharField(max_length=255, default='')
    object_id    = models.CharField(max_length=50, blank=True)
    ip_address   = models.GenericIPAddressField(null=True, blank=True)
    extra_info   = models.TextField(blank=True)
    # Keep both field names so existing data & code work
    timestamp    = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'audit_auditlog'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['-timestamp']),
            models.Index(fields=['user', '-timestamp']),
        ]

    def __str__(self):
        return f"{self.user} – {self.action} – {self.model_name}"



#--------------------------SLACK------------------------------->


class SlackSettings(models.Model):
    user           = models.OneToOneField(User, on_delete=models.CASCADE, related_name='slack_settings')
    channel_id     = models.CharField(max_length=50, blank=True)
    channel_name   = models.CharField(max_length=100, blank=True)
    is_enabled     = models.BooleanField(default=False)
    notify_tasks   = models.BooleanField(default=True)
    notify_meetings= models.BooleanField(default=True)

    def __str__(self):
        return f"{self.user.email} Slack settings"