from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User
from .models import Project, Task, Notification, NotificationPreference, Department, Employee, Meeting, Document, Subscription, PaymentHistory, Invite, TimeEntry, AuditLog

@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('email', 'username', 'role', 'is_staff', 'is_active', 'created_at')
    list_filter = ('role', 'is_staff', 'is_active', 'is_superuser')
    search_fields = ('email', 'username', 'first_name', 'last_name')
    fieldsets = UserAdmin.fieldsets + (
        ('Profile', {
            'fields': ('avatar', 'job_title', 'phone', 'bio', 'role')
        }),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Profile', {
            'fields': ('email', 'avatar', 'job_title', 'phone', 'bio', 'role')
        }),
    )



#------------------PROJECTS/TASK-------------------->   

@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    pass


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    pass


#----------EMPLOYEE--------------------->

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    pass


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    pass


#------------------MEETINGS--------------------->


from .models import Meeting

@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ('title', 'organizer', 'start_time', 'end_time', 'status')
    list_filter = ('status', 'start_time', 'organizer')
    search_fields = ('title', 'description')
    filter_horizontal = ('attendees',)
    readonly_fields = ('ai_summary', 'created_at')  


#--------------------------------Documents---------------------------->   

@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'uploaded_by', 'created_at')
    list_filter = ('category', 'created_at')
    search_fields = ('title', 'description')

#-----------------BILLING--------------------->

@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ('user', 'plan', 'status', 'current_period_end')
    list_filter = ('plan', 'status', 'cancel_at_period_end')
    search_fields = ('user__email', 'stripe_customer_id', 'stripe_subscription_id')


@admin.register(PaymentHistory)
class PaymentHistoryAdmin(admin.ModelAdmin):
    list_display = ('user', 'amount', 'status', 'paid_at')
    list_filter = ('status', 'paid_at')
    search_fields = ('user__email', 'stripe_invoice_id', 'description')


#-----------------INVITES--------------------->

@admin.register(Invite)
class InviteAdmin(admin.ModelAdmin):
    list_display = ('email', 'role', 'invited_by', 'is_used', 'created_at')
    list_filter = ('role', 'is_used', 'created_at')
    search_fields = ('email', 'invited_by__email')
    readonly_fields = ('token', 'created_at')   


#--------------------------------TIMETRACKING---------------------------->   

@admin.register(TimeEntry)
class TimeEntryAdmin(admin.ModelAdmin):
    list_display = ('user', 'task', 'project', 'hours', 'date', 'is_billable')
    list_filter = ('is_billable', 'date', 'user', 'project')
    search_fields = ('user__email', 'description', 'task__title', 'project__name')
    readonly_fields = ('created_at',)


# ---------------------Notifications-------------------------------

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('recipient', 'sender', 'notif_type', 'title', 'is_read', 'created_at')
    list_filter = ('is_read', 'notif_type')
    search_fields = ('recipient__email', 'title', 'message')
    readonly_fields = ('created_at',)

@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ('user', 'task_assigned', 'task_due', 'task_completed', 'project_update', 'meeting_reminder', 'meeting_created')
    list_filter = ('task_assigned', 'task_due', 'task_completed')
    search_fields = ('user__email',)


# ---------------------Audit log-------------------------------

@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'user', 'action', 'model_name', 'object_repr', 'ip_address')
    list_filter = ('action', 'model_name', 'timestamp')
    search_fields = ('user__email', 'model_name', 'object_repr')
    readonly_fields = ('timestamp',)


